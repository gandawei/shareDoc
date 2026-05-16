from jinja2 import Environment, FileSystemLoader

env = Environment(loader=FileSystemLoader("server/templates"), cache_size=0)
try:
    t = env.get_template("login_form.html")
    print("login_form.html OK")
    t = env.get_template("base.html")
    print("base.html OK")
    t = env.get_template("login.html")
    print("login.html OK")
    t = env.get_template("list.html")
    print("list.html OK")
    t = env.get_template("admin.html")
    print("admin.html OK")
    print("All templates load OK")
except Exception as e:
    print(f"FAILED: {e}")
