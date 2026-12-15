"""Option lists shared by the CLI wizard and the web UI form."""

from typing import Any, Dict, List, Optional

from vibedapps.pipeline import ProjectSpec

CONTRACT_FEATURES: Dict[str, List[str]] = {
    "erc20": ["mintable", "burnable", "pausable", "snapshot", "permit"],
    "erc721": ["mintable", "burnable", "enumerable", "uri_storage", "royalties"],
    "erc1155": ["mintable", "burnable", "pausable", "supply_tracking"],
    "dao": ["voting", "timelock", "treasury", "delegation"],
    "defi": ["staking", "liquidity_pool", "yield_farming", "flash_loans"],
    "marketplace": ["auction", "fixed_price", "offers", "royalties"],
    "custom": [],
}

BACKENDS: Dict[str, str] = {
    "express": "javascript",
    "hardhat": "javascript",
    "truffle": "javascript",
    "flask": "python",
    "fastapi": "python",
    "django": "python",
    "minimal": "javascript",
}

FRONTENDS: List[str] = ["react", "vue", "nextjs", "html"]

NETWORKS: List[str] = ["ethereum-sepolia", "ethereum", "polygon", "bsc", "arbitrum"]

WALLETS: List[str] = ["MetaMask", "WalletConnect", "Coinbase Wallet"]

# "auto" means let the generator pick; the rest match ProjectSpec.generationStrategy
STRATEGIES: List[str] = ["auto", "llm_only", "tool_based", "hybrid"]


def options_payload() -> Dict[str, Any]:
    """Everything a form needs to build itself, in one JSON-ready dict."""
    return {
        "contractTypes": CONTRACT_FEATURES,
        "backends": BACKENDS,
        "frontends": FRONTENDS,
        "networks": NETWORKS,
        "wallets": WALLETS,
        "strategies": STRATEGIES,
    }


def validate_spec(spec: ProjectSpec) -> ProjectSpec:
    """Reject values the pipeline has no handling for; map "auto" to None.

    Raises ValueError listing every problem found.
    """
    problems = []
    if spec.contractType not in CONTRACT_FEATURES:
        problems.append(f"contractType must be one of {sorted(CONTRACT_FEATURES)}")
    backend_language = BACKENDS.get(spec.backendType)
    if backend_language is None:
        problems.append(f"backendType must be one of {sorted(BACKENDS)}")
    elif "backendLanguage" in spec.model_fields_set and spec.backendLanguage != backend_language:
        problems.append(f"backendLanguage must be {backend_language} for backendType {spec.backendType}")
    if spec.frontendFramework not in FRONTENDS:
        problems.append(f"frontendFramework must be one of {FRONTENDS}")
    strategy: Optional[str] = spec.generationStrategy
    if strategy == STRATEGIES[0]:
        strategy = None
    if strategy is not None and strategy not in STRATEGIES[1:]:
        problems.append(f"generationStrategy must be one of {STRATEGIES}")
    if problems:
        raise ValueError("; ".join(problems))
    return spec.model_copy(update={"generationStrategy": strategy, "backendLanguage": backend_language})
