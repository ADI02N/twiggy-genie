"""Create a reviewed source bundle without local secrets, data stores or dependencies."""
from pathlib import Path
import os
import zipfile


ROOT=Path(__file__).resolve().parent
ROOT_FILES={"run.py","test_runner.py","evaluate.py","smoke_mcp.py","check_llm.py","build_package.py",
    "requirements.txt","Dockerfile","compose.yaml","render.yaml","README.md","ARCHITECTURE.md",
    "AI_HANDOFF.md","MASTER_IMPLEMENTATION_PROMPT.md","REQUIREMENTS_REVIEW.md","PHASE1_VERIFICATION.md","LLM_VERIFICATION.md",
    "FEATURE_COMPLETION.md","INTERVIEW_GUIDE.md","SUBMISSION_CHECKLIST.md","UI_RESEARCH.md","UI_DESIGN.md","SCORECARD_REVIEW.md",".env.example",".gitignore",".dockerignore",
    "eval_results.json","eval_results_audit.json","eval_results_features.json","eval_results_marketplace.json","eval_results_llm.json","eval_results_llm_paced.json"}
FOLDERS={"app","web","data","tests",".github"}
SUFFIXES={".py",".js",".cjs",".css",".html",".json",".md",".yml",".yaml",".svg",".png",".webp",".ttf",".txt"}


def build():
    secrets=[os.getenv(k,"") for k in ("LLM_API_KEY","GROQ_API_KEY")]
    env=ROOT/".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith(("LLM_API_KEY=","GROQ_API_KEY=")):
                secrets.append(line.split("=",1)[1].strip().strip("\"'"))
    secrets=[s.encode() for s in secrets if s]
    files=[]
    for path in ROOT.rglob("*"):
        rel=path.relative_to(ROOT)
        if not path.is_file() or any(p in {".venv",".deps","dist",".git","__pycache__",".pytest_cache",".codex",".agents",".aws"} for p in rel.parts):
            continue
        if not ((len(rel.parts)==1 and path.name in ROOT_FILES) or (rel.parts[0] in FOLDERS and path.suffix in SUFFIXES)):
            continue
        data=path.read_bytes()
        if any(secret in data for secret in secrets):
            raise RuntimeError("Credential detected in source file: "+str(rel))
        files.append((path,rel))
    output=ROOT/"dist"/"twiggy-genie-ready.zip"
    output.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(output,"w",zipfile.ZIP_DEFLATED) as bundle:
        for path,rel in sorted(files):bundle.write(path,Path("twiggy-genie")/rel)
    with zipfile.ZipFile(output) as bundle:
        assert not any(Path(n).name==".env" or ".sqlite3" in n for n in bundle.namelist())
        assert bundle.testzip() is None
    print(f"Created {output.name}: {len(files)} files, {output.stat().st_size} bytes; no local credentials or databases included.")


if __name__=="__main__":build()
