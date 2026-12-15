"""
Test generator agent.

Reads the contract ABI and produces a Hardhat/ethers.js test suite: unit
tests per function, feature tests (minting, burning, pausing), and a few
security checks.
"""

import re
from typing import Any, Dict, List, Optional, Set

from vibedapps.agents.base_agent import AgentConfig, BaseAgent
from vibedapps.errors.exceptions import ValidationError
from vibedapps.llm.openai_service import OpenAIService
from vibedapps.memory.memory_store import InMemoryStore, MemoryStore

# Public functions (name -> arity) a contract gains from each OpenZeppelin
# parent. Lets the generator know what is callable in LLM-only mode, where the
# ABI is a placeholder and the source only declares the contract's own functions.
_INHERITED_FUNCTIONS: Dict[str, Dict[str, int]] = {
    "ERC20": {
        "name": 0, "symbol": 0, "decimals": 0, "totalSupply": 0, "balanceOf": 1,
        "transfer": 2, "approve": 2, "allowance": 2, "transferFrom": 3,
    },
    "ERC20Burnable": {"burn": 1, "burnFrom": 2},
    "ERC20Pausable": {"paused": 0},
    "ERC721": {
        "name": 0, "symbol": 0, "balanceOf": 1, "ownerOf": 1, "approve": 2,
        "transferFrom": 3, "safeTransferFrom": 3,
    },
    "ERC721Burnable": {"burn": 1},
    "ERC721Pausable": {"paused": 0},
    "ERC1155": {"balanceOf": 2, "safeTransferFrom": 5, "safeBatchTransferFrom": 5},
    "ERC1155Burnable": {"burn": 3, "burnBatch": 3},
    "ERC1155Pausable": {"paused": 0},
    "Pausable": {"paused": 0},
    "Ownable": {"owner": 0, "transferOwnership": 1},
}

_TOKEN_STANDARDS = ("erc1155", "erc721", "erc20")


class TestGeneratorAgent(BaseAgent):
    """Agent that writes Hardhat test suites for generated contracts."""

    def __init__(
            self,
            config: Optional[AgentConfig] = None,
            memory_store: Optional[MemoryStore] = None,
            llm_service: Optional[OpenAIService] = None
    ):
        # Default config if not provided
        if not config:
            config = AgentConfig(
                name="Test Generator",
                description="Generates comprehensive test suites for smart contracts including unit, integration, and security tests",
                capabilities=["hardhat-tests", "unit-tests", "integration-tests", "security-tests"],
                model="gpt-4o",
                temperature=0.3,
                system_prompt=(
                    "You are a specialized agent for generating comprehensive test suites for smart contracts. "
                    "You excel at creating thorough tests that cover all functions, edge cases, and security concerns. "
                    "You generate tests using Hardhat with ethers.js, following best practices for smart contract testing."
                )
            )

        super().__init__(config, memory_store or InMemoryStore(), llm_service)

    @staticmethod
    def _extract_constructor_inputs(
        contract_abi: List[Dict[str, Any]],
        contract_source: str = ""
    ) -> List[Dict[str, str]]:
        """
        Determine the contract's constructor parameters.

        Prefers the ABI (exact, available when the contract was compiled);
        falls back to parsing the Solidity source, which is all we have in
        LLM-only mode where the ABI is a placeholder.

        Returns:
            List of {"type": ..., "name": ...} dicts (empty = no-arg constructor)
        """
        for item in contract_abi or []:
            if item.get("type") == "constructor":
                return [
                    {"type": inp.get("type", "uint256"), "name": inp.get("name", "")}
                    for inp in item.get("inputs", [])
                ]

        match = re.search(r"constructor\s*\(([^)]*)\)", contract_source or "")
        if not match:
            return []
        params = match.group(1).strip()
        if not params:
            return []
        inputs = []
        for raw in params.split(","):
            parts = raw.split()  # e.g. "uint256 initialSupply", "string memory name_"
            if not parts:
                continue
            inputs.append({
                "type": parts[0],
                "name": parts[-1] if len(parts) > 1 else ""
            })
        return inputs

    @staticmethod
    def _js_value_for_arg(sol_type: str, name: str) -> str:
        """Pick a reasonable JS literal for a constructor argument."""
        name_lower = (name or "").lower()
        if sol_type.endswith("[]"):
            return "[]"
        if sol_type.startswith("uint") or sol_type.startswith("int"):
            # Token contracts usually scale by 10 ** decimals() internally or
            # expect a raw supply; a plain million works for both.
            if "supply" in name_lower or "amount" in name_lower:
                return "1000000"
            if "time" in name_lower or "deadline" in name_lower:
                return "Math.floor(Date.now() / 1000) + 3600"
            return "1"
        if sol_type == "address":
            return "owner.address"
        if sol_type == "string":
            return '"Test"'
        if sol_type == "bool":
            return "false"
        if sol_type == "bytes32":
            return "ethers.ZeroHash"
        if sol_type.startswith("bytes"):
            return '"0x"'
        return "0"

    @staticmethod
    def _contract_parents(contract_source: str) -> List[str]:
        """Names in the contract's `is ...` inheritance list."""
        match = re.search(r"\bcontract\s+\w+\s+is\s+([^{]+)\{", contract_source or "")
        if not match:
            return []
        parents = re.sub(r"\([^)]*\)", "", match.group(1))
        return [p.strip() for p in parents.split(",") if p.strip()]

    @classmethod
    def _contract_functions(
        cls,
        contract_abi: List[Dict[str, Any]],
        contract_source: str = ""
    ) -> Dict[str, Set[int]]:
        """
        Map function name -> set of arities the contract exposes.

        Combines the ABI (complete when compiled), the functions declared in
        the source, and the public API of the OpenZeppelin parents it inherits.
        """
        functions: Dict[str, Set[int]] = {}
        for item in contract_abi or []:
            if item.get("type") == "function" and item.get("name"):
                functions.setdefault(item["name"], set()).add(len(item.get("inputs", [])))
        source = contract_source or ""
        for match in re.finditer(r"\bfunction\s+(\w+)\s*\(([^)]*)\)", source):
            params = [p for p in match.group(2).split(",") if p.strip()]
            functions.setdefault(match.group(1), set()).add(len(params))
        for parent in cls._contract_parents(source):
            for name, arity in _INHERITED_FUNCTIONS.get(parent, {}).items():
                functions.setdefault(name, set()).add(arity)
        return functions

    @staticmethod
    def _token_standard(
        contract_type: str,
        parents: List[str],
        contract_features: List[str]
    ) -> str:
        """Which token standard (erc20/erc721/erc1155) the contract follows, or ''."""
        for standard in _TOKEN_STANDARDS:
            if any(p.lower().startswith(standard) for p in parents):
                return standard
        contract_type = (contract_type or "").lower()
        if contract_type in _TOKEN_STANDARDS:
            return contract_type
        features = [f.lower() for f in contract_features]
        for standard in _TOKEN_STANDARDS:
            if standard in features:
                return standard
        return ""

    @staticmethod
    def _erc721_mint_call(
        functions: Dict[str, Set[int]],
        contract_abi: Optional[List[Dict[str, Any]]] = None,
        contract_source: str = "",
    ) -> Optional[Dict[str, Any]]:
        """How to mint one NFT, or None if not mintable.

        Returns {"name": ..., "with_id": bool, "with_uri": bool}: a two-argument
        mint takes either an explicit token id or (ERC721URIStorage) a URI.
        """
        for name in ("safeMint", "mint"):
            if 1 in functions.get(name, ()):
                return {"name": name, "with_id": False, "with_uri": False}
        for name in ("safeMint", "mint"):
            if 2 in functions.get(name, ()):
                second_type = ""
                for item in contract_abi or []:
                    inputs = item.get("inputs", [])
                    if item.get("type") == "function" and item.get("name") == name and len(inputs) == 2:
                        second_type = inputs[1].get("type", "")
                        break
                if not second_type:
                    match = re.search(rf"\bfunction\s+{name}\s*\(\s*address\s+\w+\s*,\s*(\w+)", contract_source or "")
                    second_type = match.group(1) if match else ""
                with_uri = second_type == "string"
                return {"name": name, "with_id": not with_uri, "with_uri": with_uri}
        return None

    def _generate_test_template(
        self,
        contract_name: str,
        contract_abi: List[Dict[str, Any]],
        contract_features: List[str],
        contract_source: str = "",
        contract_type: str = ""
    ) -> str:
        """
        Generate Hardhat test template with test cases for all contract functions.

        Args:
            contract_name: Name of the contract
            contract_abi: Contract ABI
            contract_features: List of features (ERC20, Mintable, etc.)
            contract_source: Solidity source (constructor-arg fallback)
            contract_type: Contract type from the spec (erc20, erc721, ...)

        Returns:
            Complete test file as string
        """
        contract_var = contract_name.lower()
        available = self._contract_functions(contract_abi, contract_source)
        standard = self._token_standard(
            contract_type, self._contract_parents(contract_source), contract_features
        )

        def has(name: str, arity: int) -> bool:
            return arity in available.get(name, ())

        ownable = has("owner", 0)
        erc20_like = standard == "erc20" and has("transfer", 2) and has("balanceOf", 1)
        erc721_mint = (
            self._erc721_mint_call(available, contract_abi, contract_source) if standard == "erc721" else None
        )
        erc1155_mint = standard == "erc1155" and has("mint", 4) and has("balanceOf", 2)
        # Deployment must match the contract's constructor signature
        constructor_inputs = self._extract_constructor_inputs(contract_abi, contract_source)
        deploy_args = ", ".join(
            self._js_value_for_arg(inp["type"], inp["name"]) for inp in constructor_inputs
        )
        constructor_comment = ""
        if constructor_inputs:
            signature = ", ".join(
                f"{inp['type']} {inp['name']}".strip() for inp in constructor_inputs
            )
            constructor_comment = f" // constructor({signature})"

        # Extract functions from ABI
        functions = [item for item in contract_abi if item.get("type") == "function"]

        # Categorize functions
        view_functions = [f for f in functions if f.get("stateMutability") in ["view", "pure"]]
        write_functions = [f for f in functions if f.get("stateMutability") not in ["view", "pure"]]

        # Start building test file
        test_code = f"""const {{ expect }} = require("chai");
const {{ ethers }} = require("hardhat");

describe("{contract_name}", function () {{
  let {contract_name.lower()};
  let owner;
  let addr1;
  let addr2;
  let addrs;

  beforeEach(async function () {{
    // Get signers
    [owner, addr1, addr2, ...addrs] = await ethers.getSigners();

    // Deploy contract{constructor_comment}
    const {contract_name}Factory = await ethers.getContractFactory("{contract_name}");
    {contract_name.lower()} = await {contract_name}Factory.deploy({deploy_args});
    await {contract_name.lower()}.waitForDeployment();
  }});

"""

        if erc721_mint:
            if erc721_mint["with_id"]:
                mint_args = "to, nextTokenId++"
            elif erc721_mint["with_uri"]:
                mint_args = 'to, "ipfs://example-token-uri"'
            else:
                mint_args = "to"
            if erc721_mint["with_id"]:
                test_code += """  let nextTokenId = 1;

"""
            test_code += f"""  // Mints one token to `to` and returns its id (read from the Transfer event)
  async function mintTo(to) {{
    const tx = await {contract_var}.{erc721_mint["name"]}({mint_args});
    const receipt = await tx.wait();
    for (const log of receipt.logs) {{
      let parsed = null;
      try {{
        parsed = {contract_var}.interface.parseLog(log);
      }} catch (err) {{
        continue;
      }}
      if (parsed && parsed.name === "Transfer") {{
        return parsed.args.tokenId;
      }}
    }}
    throw new Error("mint did not emit a Transfer event");
  }}

"""

        if ownable:
            owner_check = f"      expect(await {contract_var}.owner()).to.equal(owner.address);"
        else:
            owner_check = (
                "      // This test might need adjustment based on your contract's ownership mechanism\n"
                "      // For Ownable contracts:\n"
                f"      // expect(await {contract_var}.owner()).to.equal(owner.address);"
            )

        test_code += f"""  describe("Deployment", function () {{
    it("Should set the right owner", async function () {{
{owner_check}
    }});

    it("Should deploy with correct initial state", async function () {{
      // Add deployment state checks here
      expect(await {contract_var}.getAddress()).to.be.properAddress;
    }});
  }});

"""

        # Generate tests for view functions
        if view_functions:
            test_code += """  describe("View Functions", function () {
"""
            for func in view_functions:
                func_name = func["name"]
                test_code += f"""    it("Should return correct value from {func_name}", async function () {{
      // TODO: Add specific test logic for {func_name}
      // const result = await {contract_name.lower()}.{func_name}();
      // expect(result).to.equal(expectedValue);
    }});

"""
            test_code += """  });

"""

        # Generate tests for write functions
        if write_functions:
            test_code += """  describe("State-Changing Functions", function () {
"""
            for func in write_functions:
                func_name = func["name"]
                inputs = func.get("inputs", [])

                # Generate test for successful execution
                test_code += f"""    it("Should execute {func_name} successfully", async function () {{
"""
                if inputs:
                    params_comment = ", ".join([f"{inp['name']}: {inp['type']}" for inp in inputs])
                    test_code += f"""      // Parameters: {params_comment}
      // const tx = await {contract_name.lower()}.{func_name}(/* add parameters */);
      // await tx.wait();
      // expect(await {contract_name.lower()}.someStateVar()).to.equal(expectedValue);
"""
                else:
                    test_code += f"""      // Preconditions vary (e.g. unpause() needs a paused contract)
      // const tx = await {contract_name.lower()}.{func_name}();
      // await tx.wait();
      // expect(await {contract_name.lower()}.someStateVar()).to.equal(expectedValue);
"""
                test_code += """    });

"""

                # Generate test for failure cases
                test_code += f"""    it("Should revert {func_name} with invalid parameters", async function () {{
      // await expect(
      //   {contract_name.lower()}.{func_name}(/* invalid parameters */)
      // ).to.be.revertedWith("Error message");
    }});

"""

            test_code += """  });

"""

        # Feature tests, each only when the contract exposes the functions it calls
        erc20_mint = erc20_like and has("mint", 2)
        if erc20_like:
            test_code += self._generate_erc20_tests(contract_var, erc20_mint, has("totalSupply", 0))

        if erc20_mint:
            test_code += self._generate_mintable_tests(
                contract_var, ownable, has("totalSupply", 0)
            )
        elif erc721_mint:
            test_code += self._generate_erc721_mint_tests(
                contract_var, erc721_mint, ownable, has("ownerOf", 1)
            )
        elif erc1155_mint:
            test_code += self._generate_erc1155_mint_tests(contract_var, ownable)

        if erc20_like and has("burn", 1):
            test_code += self._generate_burnable_tests(
                contract_var, erc20_mint, has("totalSupply", 0)
            )
        elif erc721_mint and has("burn", 1):
            test_code += self._generate_erc721_burn_tests(contract_var, has("ownerOf", 1))
        elif erc1155_mint and has("burn", 3):
            test_code += self._generate_erc1155_burn_tests(contract_var)

        if has("pause", 0) and has("unpause", 0) and has("paused", 0):
            if erc20_like:
                paused_action = f"{contract_var}.transfer(addr1.address, ethers.parseEther(\"100\"))"
            elif erc721_mint:
                paused_action = "mintTo(addr1.address)"
            elif erc1155_mint:
                paused_action = f"{contract_var}.mint(addr1.address, 1, 1, \"0x\")"
            else:
                paused_action = ""
            test_code += self._generate_pausable_tests(contract_var, ownable, paused_action)

        # Security tests
        if erc20_like:
            zero_address_action = f"{contract_var}.transfer(ethers.ZeroAddress, ethers.parseEther(\"100\"))"
        elif erc721_mint:
            zero_address_action = "mintTo(ethers.ZeroAddress)"
        elif erc1155_mint:
            zero_address_action = f"{contract_var}.mint(ethers.ZeroAddress, 1, 100, \"0x\")"
        else:
            zero_address_action = ""
        test_code += self._generate_security_tests(contract_var, zero_address_action, erc20_like)

        # Close describe block
        test_code += """});
"""

        return test_code

    def _generate_erc20_tests(self, contract_var: str, can_mint: bool, has_total_supply: bool) -> str:
        """Generate ERC20-specific test cases"""
        if can_mint:
            fund_owner = f'          await {contract_var}.mint(owner.address, ethers.parseEther("1000"));'
        else:
            fund_owner = "          this.skip();"
        return f"""  describe("ERC20 Functionality", function () {{
    it("Should have correct name and symbol", async function () {{
      const name = await {contract_var}.name();
      const symbol = await {contract_var}.symbol();
      expect(name).to.be.a('string');
      expect(symbol).to.be.a('string');
    }});

    describe("Transfers", function () {{
      beforeEach(async function () {{
        // Transfers need a funded owner (premint or mint)
        if ((await {contract_var}.balanceOf(owner.address)) === 0n) {{
{fund_owner}
        }}
      }});

      it("Should transfer tokens between accounts", async function () {{
        const transferAmount = ethers.parseEther("50");

        // Transfer from owner to addr1
        await {contract_var}.transfer(addr1.address, transferAmount);
        const addr1Balance = await {contract_var}.balanceOf(addr1.address);
        expect(addr1Balance).to.equal(transferAmount);
      }});

      it("Should fail if sender doesn't have enough tokens", async function () {{
        const initialBalance = await {contract_var}.balanceOf(addr1.address);

        await expect(
          {contract_var}.connect(addr1).transfer(owner.address, initialBalance + 1n)
        ).to.be.reverted;
      }});

      it("Should update balances after transfers", async function () {{
        const initialOwnerBalance = await {contract_var}.balanceOf(owner.address);
        const amount = ethers.parseEther("100");

        // Transfer from owner to addr1
        await {contract_var}.transfer(addr1.address, amount);

        // Transfer from owner to addr2
        await {contract_var}.transfer(addr2.address, amount);

        const finalOwnerBalance = await {contract_var}.balanceOf(owner.address);
        expect(finalOwnerBalance).to.equal(initialOwnerBalance - (amount * 2n));

        const addr1Balance = await {contract_var}.balanceOf(addr1.address);
        expect(addr1Balance).to.equal(amount);

        const addr2Balance = await {contract_var}.balanceOf(addr2.address);
        expect(addr2Balance).to.equal(amount);
      }});

      it("Should approve and transferFrom correctly", async function () {{
        const amount = ethers.parseEther("100");

        // Owner approves addr1 to spend tokens
        await {contract_var}.approve(addr1.address, amount);

        // Check allowance
        expect(await {contract_var}.allowance(owner.address, addr1.address)).to.equal(amount);

        // addr1 transfers from owner to addr2
        await {contract_var}.connect(addr1).transferFrom(owner.address, addr2.address, amount);

        // Check balances
        expect(await {contract_var}.balanceOf(addr2.address)).to.equal(amount);
      }});
    }});
  }});

"""

    def _generate_mintable_tests(
        self, contract_var: str, ownable: bool, has_total_supply: bool
    ) -> str:
        """Generate Mintable-specific test cases"""
        code = f"""  describe("Minting Functionality", function () {{
    it("Should mint tokens to an address", async function () {{
      const mintAmount = ethers.parseEther("1000");
      const initialBalance = await {contract_var}.balanceOf(addr1.address);

      await {contract_var}.mint(addr1.address, mintAmount);

      const finalBalance = await {contract_var}.balanceOf(addr1.address);
      expect(finalBalance).to.equal(initialBalance + mintAmount);
    }});

"""
        if ownable:
            code += f"""    it("Should only allow owner to mint", async function () {{
      const mintAmount = ethers.parseEther("1000");

      await expect(
        {contract_var}.connect(addr1).mint(addr2.address, mintAmount)
      ).to.be.reverted;
    }});

"""
        if has_total_supply:
            code += f"""    it("Should increase total supply when minting", async function () {{
      const mintAmount = ethers.parseEther("1000");
      const initialSupply = await {contract_var}.totalSupply();

      await {contract_var}.mint(addr1.address, mintAmount);

      const finalSupply = await {contract_var}.totalSupply();
      expect(finalSupply).to.equal(initialSupply + mintAmount);
    }});

"""
        return code + """  });

"""

    def _generate_erc721_mint_tests(
        self,
        contract_var: str,
        mint_call: Dict[str, Any],
        ownable: bool,
        has_owner_of: bool
    ) -> str:
        """Generate ERC721 minting test cases (uses the mintTo helper)"""
        if mint_call["with_id"]:
            mint_args = "addr2.address, 9999"
        elif mint_call.get("with_uri"):
            mint_args = 'addr2.address, "ipfs://example-token-uri"'
        else:
            mint_args = "addr2.address"
        code = f"""  describe("Minting Functionality", function () {{
    it("Should mint a token to an address", async function () {{
      const initialBalance = await {contract_var}.balanceOf(addr1.address);

      await mintTo(addr1.address);

      const finalBalance = await {contract_var}.balanceOf(addr1.address);
      expect(finalBalance).to.equal(initialBalance + 1n);
    }});

"""
        if has_owner_of:
            code += f"""    it("Should record the minted token's owner", async function () {{
      const tokenId = await mintTo(addr1.address);
      expect(await {contract_var}.ownerOf(tokenId)).to.equal(addr1.address);
    }});

"""
        if ownable:
            code += f"""    it("Should only allow owner to mint", async function () {{
      await expect(
        {contract_var}.connect(addr1).{mint_call["name"]}({mint_args})
      ).to.be.reverted;
    }});

"""
        return code + """  });

"""

    def _generate_erc721_burn_tests(self, contract_var: str, has_owner_of: bool) -> str:
        """Generate ERC721 burning test cases"""
        code = f"""  describe("Burning Functionality", function () {{
    it("Should burn a token owned by the sender", async function () {{
      const tokenId = await mintTo(addr1.address);
      const initialBalance = await {contract_var}.balanceOf(addr1.address);

      await {contract_var}.connect(addr1).burn(tokenId);

      expect(await {contract_var}.balanceOf(addr1.address)).to.equal(initialBalance - 1n);
"""
        if has_owner_of:
            code += f"""      await expect({contract_var}.ownerOf(tokenId)).to.be.reverted;
"""
        code += f"""    }});

    it("Should not let a non-owner burn the token", async function () {{
      const tokenId = await mintTo(addr1.address);

      await expect(
        {contract_var}.connect(addr2).burn(tokenId)
      ).to.be.reverted;
    }});
  }});

"""
        return code

    def _generate_erc1155_mint_tests(self, contract_var: str, ownable: bool) -> str:
        """Generate ERC1155 minting test cases"""
        code = f"""  describe("Minting Functionality", function () {{
    it("Should mint tokens of an id to an address", async function () {{
      const initialBalance = await {contract_var}.balanceOf(addr1.address, 1);

      await {contract_var}.mint(addr1.address, 1, 100, "0x");

      const finalBalance = await {contract_var}.balanceOf(addr1.address, 1);
      expect(finalBalance).to.equal(initialBalance + 100n);
    }});

"""
        if ownable:
            code += f"""    it("Should only allow owner to mint", async function () {{
      await expect(
        {contract_var}.connect(addr1).mint(addr2.address, 1, 100, "0x")
      ).to.be.reverted;
    }});

"""
        return code + """  });

"""

    def _generate_erc1155_burn_tests(self, contract_var: str) -> str:
        """Generate ERC1155 burning test cases"""
        return f"""  describe("Burning Functionality", function () {{
    it("Should burn tokens from the holder", async function () {{
      await {contract_var}.mint(addr1.address, 1, 100, "0x");

      await {contract_var}.connect(addr1).burn(addr1.address, 1, 40);

      expect(await {contract_var}.balanceOf(addr1.address, 1)).to.equal(60n);
    }});

    it("Should fail to burn more than balance", async function () {{
      await {contract_var}.mint(addr1.address, 1, 100, "0x");

      await expect(
        {contract_var}.connect(addr1).burn(addr1.address, 1, 101)
      ).to.be.reverted;
    }});
  }});

"""

    def _generate_burnable_tests(
        self, contract_var: str, can_mint: bool, has_total_supply: bool
    ) -> str:
        """Generate Burnable-specific test cases"""
        if can_mint:
            fund_owner = f'        await {contract_var}.mint(owner.address, ethers.parseEther("1000"));'
        else:
            fund_owner = "        this.skip();"
        code = f"""  describe("Burning Functionality", function () {{
    beforeEach(async function () {{
      // Burning needs a funded owner (premint or mint)
      if ((await {contract_var}.balanceOf(owner.address)) === 0n) {{
{fund_owner}
      }}
    }});

    it("Should burn tokens from sender", async function () {{
      const initialBalance = await {contract_var}.balanceOf(owner.address);
      const burnAmount = initialBalance / 2n;

      // Burn tokens
      await {contract_var}.burn(burnAmount);

      const finalBalance = await {contract_var}.balanceOf(owner.address);
      expect(finalBalance).to.equal(initialBalance - burnAmount);
    }});

"""
        if has_total_supply:
            code += f"""    it("Should decrease total supply when burning", async function () {{
      const burnAmount = (await {contract_var}.balanceOf(owner.address)) / 2n;
      const initialSupply = await {contract_var}.totalSupply();

      // Burn tokens
      await {contract_var}.burn(burnAmount);

      const finalSupply = await {contract_var}.totalSupply();
      expect(finalSupply).to.equal(initialSupply - burnAmount);
    }});

"""
        return code + f"""    it("Should fail to burn more than balance", async function () {{
      const balance = await {contract_var}.balanceOf(owner.address);

      await expect(
        {contract_var}.burn(balance + 1n)
      ).to.be.reverted;
    }});
  }});

"""

    def _generate_pausable_tests(self, contract_var: str, ownable: bool, paused_action: str) -> str:
        """Generate Pausable-specific test cases"""
        code = f"""  describe("Pausable Functionality", function () {{
    it("Should pause and unpause", async function () {{
      await {contract_var}.pause();
      expect(await {contract_var}.paused()).to.equal(true);

      await {contract_var}.unpause();
      expect(await {contract_var}.paused()).to.equal(false);
    }});

"""
        if paused_action:
            code += f"""    it("Should block token movement when paused", async function () {{
      await {contract_var}.pause();

      // OpenZeppelin v5 uses custom errors instead of revert strings
      await expect(
        {paused_action}
      ).to.be.revertedWithCustomError({contract_var}, "EnforcedPause");
    }});

"""
        if ownable:
            code += f"""    it("Should only allow owner to pause", async function () {{
      await expect(
        {contract_var}.connect(addr1).pause()
      ).to.be.reverted;
    }});

"""
        return code + """  });

"""

    def _generate_security_tests(
        self, contract_var: str, zero_address_action: str, can_transfer: bool
    ) -> str:
        """Generate security-focused test cases"""
        code = """  describe("Security Tests", function () {
    it("Should prevent reentrancy attacks", async function () {
      // Add reentrancy test if applicable
      // This is a placeholder - adjust based on contract functionality
    });

"""
        if zero_address_action:
            code += f"""    it("Should handle zero address correctly", async function () {{
      // Most contracts should reject zero address
      await expect(
        {zero_address_action}
      ).to.be.reverted;
    }});

"""
        if can_transfer:
            code += f"""    it("Should handle zero amount correctly", async function () {{
      // Test with zero amount - should typically succeed but not change state
      await {contract_var}.transfer(addr1.address, 0);
    }});

"""
        return code + """    it("Should check for integer overflow/underflow", async function () {
      // Modern Solidity 0.8+ has built-in overflow checks
      // This test verifies that behavior
      const maxUint256 = ethers.MaxUint256;

      // This should revert due to overflow protection
      // Adjust based on your contract's specific functions
    });
  });

"""

    async def specialized_capability(self, **kwargs) -> Any:
        """Generate comprehensive test suite for a smart contract."""
        specifications = kwargs.get("specifications", {})
        generation_context = kwargs.get("context")

        if not specifications and not generation_context:
            raise ValidationError("No specifications or context provided")

        # Extract contract details
        contract_name = "MyContract"
        contract_abi = []
        contract_features = []
        contract_source = ""
        contract_type = specifications.get("contractType", "")

        # Get from context if available
        if generation_context:
            primary_contract = generation_context.get_primary_contract()
            if primary_contract:
                contract_name = primary_contract.name
                contract_abi = primary_contract.abi
                contract_source = primary_contract.source_code or ""
                # Extract features from specifications if available
                if hasattr(generation_context, 'specifications'):
                    contract_specs = generation_context.specifications.get("contractFeatures", {})
                    contract_features = [k for k, v in contract_specs.items() if v]
                    contract_type = contract_type or generation_context.specifications.get("contractType", "")

        # Fall back to specifications
        if not contract_abi:
            contract_details = specifications.get("contractDetails", {})
            contract_name = contract_details.get("contract_name", contract_name)
            contract_abi = contract_details.get("contract_abi", [])
            contract_source = contract_source or contract_details.get("contract_code", "")

        if not contract_features:
            contract_specs = specifications.get("contractFeatures", {})
            contract_features = [k for k, v in contract_specs.items() if v] if isinstance(contract_specs, dict) else []

        # Generate test file
        test_content = self._generate_test_template(
            contract_name=contract_name,
            contract_abi=contract_abi,
            contract_features=contract_features,
            contract_source=contract_source,
            contract_type=contract_type
        )

        # Count test cases (rough estimate based on "it(" occurrences)
        test_count = test_content.count('it("')

        # Create test file structure
        test_files = {
            f"test/{contract_name}.test.js": test_content
        }

        # Store in memory
        await self.memory.store_knowledge(
            self.id, f"tests_{contract_name}", test_files
        )

        return {
            "contract_name": contract_name,
            "test_count": test_count,
            "files": test_files,
            "framework": "hardhat"
        }
