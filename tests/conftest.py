"""Shared test helpers."""


def fake_result(**overrides):
    """A minimal generation result, as DAppGenerator.generate would return it."""
    result = {
        "project_id": "test-id",
        "spec": {"projectName": "Demo", "projectDescription": "A demo", "contractType": "erc20"},
        "generation_strategy": "llm_only",
        "tools_used": [],
        "fallback_occurred": False,
        "files": {
            "contract": {
                "contract_name": "Demo",
                "contract_code": "// SPDX-License-Identifier: MIT\ncontract Demo {}\n",
            },
            "backend": {"files": {"app.js": "// backend\n"}},
            "frontend": {"files": {"src/App.js": "// frontend\n"}},
            "tests": {"files": {"test/Demo.test.js": "// tests\n"}},
            "integration": {"files": {"package.json": "{}\n"}},
            # Same shape SmartContractAuditAgent.specialized_capability returns
            "audit": {
                "summary": "Looks fine overall.",
                "risk_level": "Low",
                "vulnerabilities": [
                    {
                        "title": "Unbounded mint",
                        "severity": "Low",
                        "location": "mint()",
                        "description": "Owner can mint without a cap.",
                        "recommendation": "Add a supply cap.",
                    },
                ],
                "recommendations": [{"title": "Add events for admin actions", "description": ""}],
                "gas_optimizations": ["Mark constants immutable"],
                "code_quality": [],
                "static_analysis": {"potential_issues": []},
            },
        },
    }
    result["files"].update(overrides)
    return result
