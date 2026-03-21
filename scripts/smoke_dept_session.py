# smoke_dept_session.py

from meta_orchestrator.dept_session import DeptSession
import traceback


def run_smoke(dept: str, request: str) -> None:
    print(f"\n=== SMOKE TEST: dept={dept} ===")
    session = DeptSession(dept=dept)
    try:
        session.load()
        session.start()
        result = session.run(request)
        print("\n--- FINAL OUTPUT (first 400 chars) ---\n")
        print((result.get("final_output") or "")[:400])
        print("\n--- STATS ---\n")
        print(result.get("stats"))
    except Exception:
        print("\n[SMOKE TEST ERROR] Exception during session.run():\n")
        traceback.print_exc()
    finally:
        try:
            session.close()
        except Exception:
            print("\n[SMOKE TEST ERROR] Exception during session.close():\n")
            traceback.print_exc()


if __name__ == "__main__":
    run_smoke("python", "Write a simple FastAPI hello world endpoint.")
