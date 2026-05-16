"""Server diagnosis - run on the deployment server"""
import sys
print(f"Python: {sys.version}")

try:
    import jinja2
    print(f"jinja2: {jinja2.__version__}")
except Exception as e:
    print(f"jinja2: ERROR - {e}")

try:
    import starlette
    print(f"starlette: {starlette.__version__}")
except Exception as e:
    print(f"starlette: ERROR - {e}")

try:
    import fastapi
    print(f"fastapi: {fastapi.__version__}")
except Exception as e:
    print(f"fastapi: ERROR - {e}")

# Test 1: Pure Jinja2
print("\n--- Test 1: Pure Jinja2 ---")
try:
    from jinja2 import Environment, FileSystemLoader
    env = Environment(loader=FileSystemLoader("server/templates"))
    t = env.get_template("login.html")
    print("Pure Jinja2: OK")
except Exception as e:
    print(f"Pure Jinja2: FAILED - {e}")

# Test 2: Starlette Jinja2Templates
print("\n--- Test 2: Starlette Jinja2Templates ---")
try:
    from starlette.templating import Jinja2Templates
    tpl = Jinja2Templates(directory="server/templates")
    t = tpl.get_template("login.html")
    print(f"Starlette get_template: OK, type={type(t)}")
except Exception as e:
    print(f"Starlette get_template: FAILED - {type(e).__name__}: {e}")

# Test 3: TemplateResponse
print("\n--- Test 3: TemplateResponse ---")
try:
    from starlette.templating import Jinja2Templates
    from starlette.requests import Request
    tpl = Jinja2Templates(directory="server/templates")
    # Create a minimal scope for Request
    scope = {"type": "http", "method": "GET", "path": "/", "headers": []}
    req = Request(scope)
    resp = tpl.TemplateResponse("login.html", {"request": req, "user": None})
    print(f"TemplateResponse: OK, body_length={len(resp.body)}")
except Exception as e:
    print(f"TemplateResponse: FAILED - {type(e).__name__}: {e}")

# Test 4: With cache_size=0
print("\n--- Test 4: cache_size=0 ---")
try:
    from starlette.templating import Jinja2Templates
    tpl = Jinja2Templates(directory="server/templates")
    tpl.env.cache_size = 0
    t = tpl.get_template("login.html")
    print(f"cache_size=0: OK")
except Exception as e:
    print(f"cache_size=0: FAILED - {type(e).__name__}: {e}")

# Test 5: Database
print("\n--- Test 5: Database ---")
try:
    from server.database import init_db, get_db
    init_db()
    db = next(get_db())
    from server.models import User
    users = db.query(User).count()
    print(f"Database: OK, {users} users")
except Exception as e:
    print(f"Database: FAILED - {type(e).__name__}: {e}")

print("\n=== Diagnosis complete ===")
