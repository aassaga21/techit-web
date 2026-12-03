import os
import pymssql
from flask import Flask, render_template_string

app = Flask(__name__)

PAGE = """
<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <title>Tech IT – Espace clients</title>
  <style>
    body { font-family: Segoe UI, Arial, sans-serif; margin: 0; background: #f4f6f9; color: #222; }
    header { background: #0b3d91; color: #fff; padding: 24px 40px; }
    main { padding: 30px 40px; }
    table { border-collapse: collapse; width: 100%; background: #fff; }
    th, td { padding: 10px; border-bottom: 1px solid #ddd; text-align: left; }
    th { background: #e8eef9; }
    .ok { color: #1a7f37; } .err { color: #c62828; }
  </style>
</head>
<body>
  <header>
    <h1>Tech IT</h1>
    <p>Site vitrine hébergé sur Azure App Service (plan F1)</p>
  </header>
  <main>
    {% if error %}
      <p class="err">Connexion à la base impossible : {{ error }}</p>
    {% else %}
      <p class="ok">Connexion à <b>sqldb-techit-clients</b> réussie – {{ customers|length }} clients affichés.</p>
      <table>
        <tr><th>ID</th><th>Prénom</th><th>Nom</th><th>Entreprise</th></tr>
        {% for c in customers %}
        <tr><td>{{ c.CustomerID }}</td><td>{{ c.FirstName }}</td><td>{{ c.LastName }}</td><td>{{ c.CompanyName }}</td></tr>
        {% endfor %}
      </table>
    {% endif %}
  </main>
</body>
</html>
"""


def parse_connection_string(cs):
    """Transforme la chaîne ADO.NET d'Azure en paramètres pour pymssql."""
    parts = {}
    for item in cs.split(";"):
        if "=" in item:
            key, value = item.split("=", 1)
            parts[key.strip().lower()] = value.strip()
    server = parts.get("server", "").replace("tcp:", "").split(",")[0]
    return {
        "server": server,
        "user": parts.get("user id"),
        "password": parts.get("password"),
        "database": parts.get("initial catalog") or parts.get("database"),
    }


def get_customers():
    cs = os.environ.get("SQLAZURECONNSTR_TechitDb")
    if not cs:
        raise RuntimeError("chaîne de connexion 'TechitDb' non configurée dans l'App Service")
    p = parse_connection_string(cs)
    # login_timeout élevé : la base serverless peut être en pause et mettre ~1 min à se réveiller
    with pymssql.connect(server=p["server"], user=p["user"], password=p["password"],
                         database=p["database"], port=1433, tds_version="7.4",
                         login_timeout=60) as conn:
        cursor = conn.cursor(as_dict=True)
        cursor.execute(
            "SELECT TOP 10 CustomerID, FirstName, LastName, CompanyName "
            "FROM SalesLT.Customer ORDER BY CustomerID"
        )
        return cursor.fetchall()


@app.route("/")
def index():
    try:
        return render_template_string(PAGE, customers=get_customers(), error=None)
    except Exception as e:
        return render_template_string(PAGE, customers=[], error=str(e))
