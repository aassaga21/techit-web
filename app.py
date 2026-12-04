"""Site vitrine de pâtisserie maison – Flask + Azure SQL (pymssql).

La chaîne de connexion est lue dans la variable d'environnement
SQLAZURECONNSTR_TechitDb (Chaîne de connexion « TechitDb », type SQLAzure,
configurée dans l'App Service). Aucun mot de passe n'est stocké dans le code.
"""
import os
import re

import pymssql
from flask import Flask, redirect, render_template, request, url_for

app = Flask(__name__)

BOUTIQUE = {
    "nom": os.environ.get("SHOP_NAME", "Les Douceurs d'Alex"),
    "slogan": "Pâtisseries maison, préparées à la commande",
    "zone": "Saint-Julien-en-Genevois & Genève",
    "devise": "CHF",
}

# --------------------------------------------------------------------------
# Accès à la base
# --------------------------------------------------------------------------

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


def get_conn():
    cs = os.environ.get("SQLAZURECONNSTR_TechitDb")
    if not cs:
        raise RuntimeError("chaîne de connexion 'TechitDb' non configurée dans l'App Service")
    p = parse_connection_string(cs)
    # login_timeout élevé : la base serverless peut être en pause (~1 min de réveil)
    return pymssql.connect(server=p["server"], user=p["user"], password=p["password"],
                           database=p["database"], port=1433, tds_version="7.4",
                           login_timeout=60)


# Création du schéma « patisserie » (idempotent : sans effet si déjà présent)
DDL = [
    "IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = 'patisserie') "
    "EXEC('CREATE SCHEMA patisserie')",

    "IF OBJECT_ID('patisserie.Categories', 'U') IS NULL "
    "CREATE TABLE patisserie.Categories ("
    " Id INT IDENTITY(1,1) PRIMARY KEY,"
    " Nom NVARCHAR(100) NOT NULL UNIQUE,"
    " Ordre INT NOT NULL DEFAULT 0)",

    "IF OBJECT_ID('patisserie.Produits', 'U') IS NULL "
    "CREATE TABLE patisserie.Produits ("
    " Id INT IDENTITY(1,1) PRIMARY KEY,"
    " CategorieId INT NOT NULL REFERENCES patisserie.Categories(Id),"
    " Nom NVARCHAR(150) NOT NULL,"
    " Description NVARCHAR(500) NOT NULL,"
    " Prix DECIMAL(6,2) NOT NULL,"
    " Unite NVARCHAR(50) NOT NULL,"
    " Emoji NVARCHAR(10) NOT NULL,"
    " Vedette BIT NOT NULL DEFAULT 0,"
    " Disponible BIT NOT NULL DEFAULT 1)",

    "IF OBJECT_ID('patisserie.Messages', 'U') IS NULL "
    "CREATE TABLE patisserie.Messages ("
    " Id INT IDENTITY(1,1) PRIMARY KEY,"
    " Nom NVARCHAR(100) NOT NULL,"
    " Email NVARCHAR(200) NOT NULL,"
    " Message NVARCHAR(2000) NOT NULL,"
    " DateEnvoi DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME())",
]

CATEGORIES = [
    ("Gâteaux", 1),
    ("Desserts à la cuillère", 2),
    ("Crêpes", 3),
    ("Cookies", 4),
]

# (catégorie, nom, description, prix, unité, emoji, vedette)
PRODUITS = [
    ("Gâteaux", "Layer cake chocolat & framboise",
     "Génoise au chocolat, ganache montée et framboises fraîches.",
     45.00, "8 parts", "🎂", 1),
    ("Gâteaux", "Layer cake vanille & fruits rouges",
     "Biscuit vanille, crème légère et fruits rouges de saison.",
     42.00, "8 parts", "🍰", 0),
    ("Gâteaux", "Marbré chocolat-vanille",
     "Le cake moelleux au beurre, comme à la maison.",
     18.00, "8 tranches", "🍫", 1),
    ("Desserts à la cuillère", "Tiramisu classique",
     "Mascarpone, biscuits imbibés de café, cacao amer.",
     6.50, "pot individuel", "☕", 1),
    ("Desserts à la cuillère", "Tiramisu spéculoos",
     "La version gourmande : crème mascarpone et spéculoos.",
     7.00, "pot individuel", "🥄", 0),
    ("Desserts à la cuillère", "Tiramisu familial",
     "Le grand format à partager, café ou spéculoos.",
     32.00, "6 à 8 parts", "🥄", 0),
    ("Crêpes", "Box de crêpes au sucre",
     "Crêpes fines et dorées, prêtes à garnir.",
     12.00, "6 crêpes", "🥞", 0),
    ("Crêpes", "Crêpes chocolat-banane",
     "Garnies de pâte à tartiner et de banane fraîche.",
     15.00, "6 crêpes", "🍌", 0),
    ("Cookies", "Cookies pépites de chocolat",
     "Croustillants dehors, moelleux dedans.",
     12.00, "boîte de 6", "🍪", 1),
    ("Cookies", "Cookies cœur fondant",
     "Un cœur coulant au chocolat au lait.",
     15.00, "boîte de 6", "🍪", 0),
]

_db_pret = False


def init_db():
    """Crée les tables et insère le catalogue au premier lancement."""
    global _db_pret
    if _db_pret:
        return
    with get_conn() as conn:
        cur = conn.cursor()
        for stmt in DDL:
            cur.execute(stmt)
        cur.execute("SELECT COUNT(*) FROM patisserie.Categories")
        if cur.fetchone()[0] == 0:
            for nom, ordre in CATEGORIES:
                cur.execute("INSERT INTO patisserie.Categories (Nom, Ordre) VALUES (%s, %d)",
                            (nom, ordre))
            for cat, nom, desc, prix, unite, emoji, vedette in PRODUITS:
                cur.execute(
                    "INSERT INTO patisserie.Produits "
                    "(CategorieId, Nom, Description, Prix, Unite, Emoji, Vedette) "
                    "SELECT Id, %s, %s, %s, %s, %s, %d FROM patisserie.Categories WHERE Nom = %s",
                    (nom, desc, prix, unite, emoji, vedette, cat))
        conn.commit()
    _db_pret = True


def requete(sql, params=None):
    init_db()
    with get_conn() as conn:
        cur = conn.cursor(as_dict=True)
        cur.execute(sql, params or ())
        return cur.fetchall()


def message_erreur(e):
    texte = str(e)
    if "40613" in texte:
        return "La base de données se réveille (mise en veille automatique). Réessayez dans une minute."
    if "40615" in texte:
        return "Accès refusé par le pare-feu du serveur SQL."
    return texte


@app.context_processor
def inject_boutique():
    return {"boutique": BOUTIQUE}


@app.template_filter("prix")
def format_prix(valeur):
    return f"{float(valeur):.2f}".replace(".", ",") + " " + BOUTIQUE["devise"]

# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------

@app.route("/")
def accueil():
    try:
        vedettes = requete(
            "SELECT TOP 4 Nom, Description, Prix, Unite, Emoji FROM patisserie.Produits "
            "WHERE Vedette = 1 AND Disponible = 1 ORDER BY Id")
        return render_template("index.html", vedettes=vedettes, erreur=None)
    except Exception as e:
        return render_template("index.html", vedettes=[], erreur=message_erreur(e))


@app.route("/carte")
def carte():
    try:
        lignes = requete(
            "SELECT c.Nom AS Categorie, p.Nom, p.Description, p.Prix, p.Unite, p.Emoji "
            "FROM patisserie.Produits p JOIN patisserie.Categories c ON c.Id = p.CategorieId "
            "WHERE p.Disponible = 1 ORDER BY c.Ordre, p.Id")
        categories = {}
        for ligne in lignes:
            categories.setdefault(ligne["Categorie"], []).append(ligne)
        return render_template("carte.html", categories=categories, erreur=None)
    except Exception as e:
        return render_template("carte.html", categories={}, erreur=message_erreur(e))


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@app.route("/contact", methods=["GET", "POST"])
def contact():
    envoye = request.args.get("envoye") == "1"
    if request.method == "GET":
        return render_template("contact.html", envoye=envoye, erreur=None, form={})

    form = {k: request.form.get(k, "").strip() for k in ("nom", "email", "message")}
    if not form["nom"] or not EMAIL_RE.match(form["email"]) or len(form["message"]) < 5:
        return render_template("contact.html", envoye=False, form=form,
                               erreur="Merci de remplir tous les champs avec une adresse e-mail valide.")
    try:
        init_db()
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("INSERT INTO patisserie.Messages (Nom, Email, Message) VALUES (%s, %s, %s)",
                        (form["nom"][:100], form["email"][:200], form["message"][:2000]))
            conn.commit()
        return redirect(url_for("contact", envoye="1"))
    except Exception as e:
        return render_template("contact.html", envoye=False, form=form, erreur=message_erreur(e))


@app.route("/sante")
def sante():
    """Point de contrôle simple : vérifie la connexion à la base."""
    try:
        nb = requete("SELECT COUNT(*) AS n FROM patisserie.Produits")[0]["n"]
        return {"statut": "ok", "base": "sqldb-techit-clients", "produits": nb}
    except Exception as e:
        return {"statut": "erreur", "detail": message_erreur(e)}, 503
