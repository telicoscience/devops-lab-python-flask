"""Guard the intended scope of the checked-in Terraform examples."""
import re
from pathlib import Path

import yaml


def test_model_has_no_infrastructure_or_external_dependencies():
    root = Path("infra/terraform")
    for path in root.rglob("*"):
        if not path.is_file() or ".terraform" in path.parts:
            continue
        assert path.name.endswith((".tf", ".tftest.hcl"))
        code = path.read_text()
        assert not re.search(
            r'\b(resource|data|provider|backend|provisioner|cloud)\s*["{]'
            r'|\b(import|required_providers)\b'
            r'|\b(file|filebase64|templatefile)\(',
            code,
        )
        for source in re.findall(r'\bsource\s*=\s*"([^"]+)"', code):
            assert source in ("../modules/scenario", "../modules/workload")
        if path.name.endswith(".tftest.hcl"):
            runs = re.findall(r'run\s+"', code)
            assert runs and len(runs) == len(re.findall(
                r'command\s*=\s*plan\b', code))
        else:
            assert '"= 1.10.5"' in code


def test_portfolio_ci_uses_the_checked_cli():
    ci = yaml.load(Path(".github/workflows/ci.yml").read_text(),
                   Loader=yaml.BaseLoader)
    job = ci["jobs"]["portfolio"]
    assert "permissions" not in job and "environment" not in job
    script = job["steps"][-1]["run"]
    assert script.index("sha256sum -c") < script.index("unzip")
    assert "bash scripts/check-portfolio.sh" in script
    assert "aws" not in script.lower()
