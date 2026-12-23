"""Run with installed requirements or the workspace's preinstalled dependency directory."""
import os
import sys
from pathlib import Path

deps = Path(__file__).parent / ".deps"
if deps.exists() and os.getenv("TWIGGY_BUNDLED_DEPS", "1") != "0":
    sys.path[:0] = [str(deps), str(deps/"win32"), str(deps/"win32/lib")]
    if os.name == "nt" and (deps/"pywin32_system32").exists():
        os.environ["PATH"] = str(deps/"pywin32_system32")+os.pathsep+os.environ["PATH"]
        os.add_dll_directory(str(deps/"pywin32_system32"))

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
    import uvicorn
    uvicorn.run("app.main:app", host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8000")))
