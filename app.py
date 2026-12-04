"""Site vitrine de pâtisserie maison – Flask + Azure SQL (pymssql).

- Chaîne de connexion : variable SQLAZURECONNSTR_TechitDb (chaîne « TechitDb »,
  type SQLAzure, configurée dans l'App Service). Aucun mot de passe dans le code.
- Clé de session : paramètre d'application SECRET_KEY (recommandé).
"""
import hashlib
import os
import re
import secrets
from datetime import date, timedelta
from decimal import Decimal
from functools import wraps

import pymssql
from flask import (Flask, abort, flash, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)


def _cle_session():
    cle = os.environ.get("SECRET_KEY")
    if cle:
        return cle
    # Repli stable : dérivée de la chaîne de connexion (secrète, identique sur toutes les instances)
    cs = os.environ.get("SQLAZURECONNSTR_TechitDb", "")
    if cs:
        return hashlib.sha256(("techit-session:" + cs).encode()).hexdigest()
    return "dev-local-uniquement"


app.secret_key = _cle_session()
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    # WEBSITE_HOSTNAME n'existe que sur App Service → cookie « Secure » en production (HTTPS)
    SESSION_COOKIE_SECURE=bool(os.environ.get("WEBSITE_HOSTNAME")),
)

BOUTIQUE = {
    "nom": os.environ.get("SHOP_NAME", "Les Douceurs d'Alex"),
    "slogan": "Pâtisseries maison, préparées à la commande",
    "zone": "Saint-Julien-en-Genevois & Genève",
    "devise": "CHF",
    "delai_jours": 2,      # délai minimum de commande
    "quantite_max": 20,    # par produit
}

# Vidéo de fond de la page d'accueil :
#  1) variable d'application HERO_VIDEO (lien https direct vers un .mp4), sinon
#  2) fichier static/videos/accueil.mp4 s'il existe, sinon pas de vidéo.
VIDEO_LOCALE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "static", "videos", "accueil.mp4")


def video_accueil():
    lien = os.environ.get("HERO_VIDEO", "").strip()
    if lien.startswith("https://"):
        return lien
    if os.path.isfile(VIDEO_LOCALE):
        return url_for("static", filename="videos/accueil.mp4")
    return None


# Épingle Pinterest affichée à droite de l'accueil (widget officiel Pinterest).
# Variable d'application PINTEREST_PIN = numéro de l'épingle ; "0" pour la masquer.
def epingle_accueil():
    pin = os.environ.get("PINTEREST_PIN", "876864989968067504").strip()
    return pin if pin.isdigit() and pin != "0" else None


STATUTS = ["En attente", "Confirmée", "Prête", "Retirée", "Annulée"]

# ==========================================================================
# Base de données
# ==========================================================================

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


# Schéma « patisserie » – idempotent (sans effet si déjà en place)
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
    " Image NVARCHAR(500) NULL,"
    " Vedette BIT NOT NULL DEFAULT 0,"
    " Disponible BIT NOT NULL DEFAULT 1)",

    # Ajout de la colonne Image si la table existait déjà (version précédente du site)
    "IF COL_LENGTH('patisserie.Produits', 'Image') IS NULL "
    "ALTER TABLE patisserie.Produits ADD Image NVARCHAR(500) NULL",

    "IF OBJECT_ID('patisserie.Messages', 'U') IS NULL "
    "CREATE TABLE patisserie.Messages ("
    " Id INT IDENTITY(1,1) PRIMARY KEY,"
    " Nom NVARCHAR(100) NOT NULL,"
    " Email NVARCHAR(200) NOT NULL,"
    " Message NVARCHAR(2000) NOT NULL,"
    " DateEnvoi DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME())",

    "IF OBJECT_ID('patisserie.Clients', 'U') IS NULL "
    "CREATE TABLE patisserie.Clients ("
    " Id INT IDENTITY(1,1) PRIMARY KEY,"
    " Nom NVARCHAR(100) NOT NULL,"
    " Email NVARCHAR(200) NOT NULL UNIQUE,"
    " MotDePasse NVARCHAR(255) NOT NULL,"
    " EstAdmin BIT NOT NULL DEFAULT 0,"
    " DateCreation DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME())",

    "IF COL_LENGTH('patisserie.Clients', 'EstAdmin') IS NULL "
    "ALTER TABLE patisserie.Clients ADD EstAdmin BIT NOT NULL DEFAULT 0",

    "IF OBJECT_ID('patisserie.Commandes', 'U') IS NULL "
    "CREATE TABLE patisserie.Commandes ("
    " Id INT IDENTITY(1,1) PRIMARY KEY,"
    " ClientId INT NOT NULL REFERENCES patisserie.Clients(Id),"
    " DateCommande DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),"
    " DateRetrait DATE NOT NULL,"
    " Message NVARCHAR(2000) NULL,"
    " Total DECIMAL(8,2) NOT NULL,"
    " Statut NVARCHAR(30) NOT NULL DEFAULT N'En attente')",

    "IF OBJECT_ID('patisserie.LignesCommande', 'U') IS NULL "
    "CREATE TABLE patisserie.LignesCommande ("
    " Id INT IDENTITY(1,1) PRIMARY KEY,"
    " CommandeId INT NOT NULL REFERENCES patisserie.Commandes(Id),"
    " ProduitId INT NOT NULL REFERENCES patisserie.Produits(Id),"
    " NomProduit NVARCHAR(150) NOT NULL,"
    " PrixUnitaire DECIMAL(6,2) NOT NULL,"
    " Quantite INT NOT NULL CHECK (Quantite BETWEEN 1 AND 20))",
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
     "Génoise au chocolat, ganache montée et framboises fraîches.", 45.00, "8 parts", "🎂", 1),
    ("Gâteaux", "Layer cake vanille & fruits rouges",
     "Biscuit vanille, crème légère et fruits rouges de saison.", 42.00, "8 parts", "🍰", 0),
    ("Gâteaux", "Marbré chocolat-vanille",
     "Le cake moelleux au beurre, comme à la maison.", 18.00, "8 tranches", "🍫", 1),
    ("Desserts à la cuillère", "Tiramisu classique",
     "Mascarpone, biscuits imbibés de café, cacao amer.", 6.50, "pot individuel", "☕", 1),
    ("Desserts à la cuillère", "Tiramisu spéculoos",
     "La version gourmande : crème mascarpone et spéculoos.", 7.00, "pot individuel", "🥄", 0),
    ("Desserts à la cuillère", "Tiramisu familial",
     "Le grand format à partager, café ou spéculoos.", 32.00, "6 à 8 parts", "🥄", 0),
    ("Crêpes", "Box de crêpes au sucre",
     "Crêpes fines et dorées, prêtes à garnir.", 12.00, "6 crêpes", "🥞", 0),
    ("Crêpes", "Crêpes chocolat-banane",
     "Garnies de pâte à tartiner et de banane fraîche.", 15.00, "6 crêpes", "🍌", 0),
    ("Cookies", "Cookies pépites de chocolat",
     "Croustillants dehors, moelleux dedans.", 12.00, "boîte de 6", "🍪", 1),
    ("Cookies", "Cookies cœur fondant",
     "Un cœur coulant au chocolat au lait.", 15.00, "boîte de 6", "🍪", 0),
]

_db_pret = False


def init_db():
    """Crée/complète les tables et insère le catalogue au premier lancement."""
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


def connexion():
    init_db()
    return get_conn()


def requete(sql, params=()):
    with connexion() as conn:
        cur = conn.cursor(as_dict=True)
        cur.execute(sql, params)
        return cur.fetchall()


# ---- Accès aux données (fonctions isolées : faciles à tester) -------------

COLONNES_PRODUIT = "p.Id, p.Nom, p.Description, p.Prix, p.Unite, p.Emoji, p.Image"


def produits_vedettes():
    return requete(f"SELECT TOP 4 {COLONNES_PRODUIT} FROM patisserie.Produits p "
                   "WHERE p.Vedette = 1 AND p.Disponible = 1 ORDER BY p.Id")


def catalogue():
    return requete(f"SELECT c.Nom AS Categorie, {COLONNES_PRODUIT} "
                   "FROM patisserie.Produits p JOIN patisserie.Categories c ON c.Id = p.CategorieId "
                   "WHERE p.Disponible = 1 ORDER BY c.Ordre, p.Id")


def produits_par_ids(ids):
    ids = [int(i) for i in ids]
    if not ids:
        return []
    marqueurs = ",".join(["%d"] * len(ids))
    return requete(f"SELECT {COLONNES_PRODUIT} FROM patisserie.Produits p "
                   f"WHERE p.Disponible = 1 AND p.Id IN ({marqueurs})", tuple(ids))


def client_par_email(email):
    lignes = requete("SELECT Id, Nom, Email, MotDePasse, EstAdmin FROM patisserie.Clients "
                     "WHERE Email = %s", (email,))
    return lignes[0] if lignes else None


def client_par_id(client_id):
    lignes = requete("SELECT Id, Nom, Email, EstAdmin FROM patisserie.Clients WHERE Id = %d",
                     (client_id,))
    return lignes[0] if lignes else None


def creer_client(nom, email, hash_mdp):
    with connexion() as conn:
        cur = conn.cursor()
        cur.execute("INSERT INTO patisserie.Clients (Nom, Email, MotDePasse) "
                    "OUTPUT INSERTED.Id VALUES (%s, %s, %s)", (nom, email, hash_mdp))
        nouvel_id = cur.fetchone()[0]
        conn.commit()
        return nouvel_id


def creer_commande(client_id, date_retrait, message, lignes, total):
    """Commande + lignes dans une seule transaction."""
    with connexion() as conn:
        cur = conn.cursor()
        cur.execute("INSERT INTO patisserie.Commandes (ClientId, DateRetrait, Message, Total) "
                    "OUTPUT INSERTED.Id VALUES (%d, %s, %s, %s)",
                    (client_id, date_retrait.isoformat(), message or None, total))
        commande_id = cur.fetchone()[0]
        for l in lignes:
            cur.execute("INSERT INTO patisserie.LignesCommande "
                        "(CommandeId, ProduitId, NomProduit, PrixUnitaire, Quantite) "
                        "VALUES (%d, %d, %s, %s, %d)",
                        (commande_id, l["Id"], l["Nom"], l["Prix"], l["Quantite"]))
        conn.commit()
        return commande_id


def commandes_du_client(client_id):
    lignes = requete(
        "SELECT c.Id, c.DateCommande, c.DateRetrait, c.Message, c.Total, c.Statut, "
        "l.NomProduit, l.PrixUnitaire, l.Quantite "
        "FROM patisserie.Commandes c JOIN patisserie.LignesCommande l ON l.CommandeId = c.Id "
        "WHERE c.ClientId = %d ORDER BY c.DateCommande DESC, l.Id", (client_id,))
    commandes = {}
    for l in lignes:
        cmd = commandes.setdefault(l["Id"], {
            "Id": l["Id"], "DateCommande": l["DateCommande"], "DateRetrait": l["DateRetrait"],
            "Message": l["Message"], "Total": l["Total"], "Statut": l["Statut"], "lignes": []})
        cmd["lignes"].append({"Nom": l["NomProduit"], "Prix": l["PrixUnitaire"],
                              "Quantite": l["Quantite"]})
    return list(commandes.values())


def toutes_commandes(statut=None):
    filtre = "WHERE c.Statut = %s " if statut else ""
    lignes = requete(
        "SELECT c.Id, c.DateCommande, c.DateRetrait, c.Message, c.Total, c.Statut, "
        "cl.Nom AS Client, cl.Email, l.NomProduit, l.PrixUnitaire, l.Quantite "
        "FROM patisserie.Commandes c "
        "JOIN patisserie.Clients cl ON cl.Id = c.ClientId "
        "JOIN patisserie.LignesCommande l ON l.CommandeId = c.Id "
        + filtre + "ORDER BY c.DateRetrait, c.Id, l.Id", (statut,) if statut else ())
    commandes = {}
    for l in lignes:
        cmd = commandes.setdefault(l["Id"], {
            "Id": l["Id"], "DateCommande": l["DateCommande"], "DateRetrait": l["DateRetrait"],
            "Message": l["Message"], "Total": l["Total"], "Statut": l["Statut"],
            "Client": l["Client"], "Email": l["Email"], "lignes": []})
        cmd["lignes"].append({"Nom": l["NomProduit"], "Prix": l["PrixUnitaire"],
                              "Quantite": l["Quantite"]})
    return list(commandes.values())


def compte_par_statut():
    lignes = requete("SELECT Statut, COUNT(*) AS n FROM patisserie.Commandes GROUP BY Statut")
    return {l["Statut"]: l["n"] for l in lignes}


def changer_statut(commande_id, statut):
    with connexion() as conn:
        cur = conn.cursor()
        cur.execute("UPDATE patisserie.Commandes SET Statut = %s WHERE Id = %d",
                    (statut, commande_id))
        conn.commit()
        return cur.rowcount


def messages_recents():
    return requete("SELECT TOP 50 Nom, Email, Message, DateEnvoi FROM patisserie.Messages "
                   "ORDER BY DateEnvoi DESC")


def enregistrer_message(nom, email, message):
    with connexion() as conn:
        cur = conn.cursor()
        cur.execute("INSERT INTO patisserie.Messages (Nom, Email, Message) VALUES (%s, %s, %s)",
                    (nom, email, message))
        conn.commit()


def message_erreur(e):
    texte = str(e)
    if "40613" in texte:
        return "La base de données se réveille (mise en veille automatique). Réessayez dans une minute."
    if "40615" in texte:
        return "Accès refusé par le pare-feu du serveur SQL."
    app.logger.exception("Erreur base de données")
    return "Une erreur technique est survenue. Merci de réessayer dans un instant."

# ==========================================================================
# Sécurité : CSRF, session client
# ==========================================================================

def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


@app.before_request
def verifier_csrf():
    if request.method == "POST":
        jeton = request.form.get("_csrf", "")
        if not jeton or not secrets.compare_digest(jeton, session.get("_csrf", "")):
            abort(400, "Formulaire expiré, merci de recharger la page.")


def client_connecte():
    return session.get("client")


def connexion_requise(vue):
    @wraps(vue)
    def wrapper(*args, **kwargs):
        if not client_connecte():
            flash("Connectez-vous pour accéder à cette page.", "info")
            # Après un POST (ex. valider la commande), on revient au panier plutôt qu'à l'URL du POST
            suite = request.path if request.method == "GET" else url_for("panier_page")
            return redirect(url_for("connexion_page", next=suite))
        return vue(*args, **kwargs)
    return wrapper


def emails_admin():
    """Comptes admin définis par le paramètre d'application ADMIN_EMAILS (séparés par des virgules)."""
    return {e.strip().lower() for e in os.environ.get("ADMIN_EMAILS", "").split(",") if e.strip()}


def est_admin(compte):
    return bool(compte and (compte.get("EstAdmin") or compte.get("Email", "").lower() in emails_admin()))


def admin_requis(vue):
    @wraps(vue)
    def wrapper(*args, **kwargs):
        c = client_connecte()
        if not c:
            return redirect(url_for("connexion_page", next=request.path))
        try:
            compte = client_par_id(c["id"])  # rôle revérifié en base à chaque requête
        except Exception as e:
            flash(message_erreur(e), "erreur")
            return redirect(url_for("accueil"))
        if not est_admin(compte):
            abort(403)
        return vue(*args, **kwargs)
    return wrapper


def chemin_sur(cible):
    """Évite les redirections vers un autre site (open redirect)."""
    if cible and cible.startswith("/") and not cible.startswith("//"):
        return cible
    return url_for("accueil")

# ==========================================================================
# Panier (stocké dans la session signée)
# ==========================================================================

def panier():
    return session.setdefault("panier", {})


def nb_articles():
    return sum(session.get("panier", {}).values())


def contenu_panier():
    p = session.get("panier", {})
    produits = produits_par_ids(p.keys())
    lignes, total = [], Decimal("0")
    for prod in produits:
        qte = p.get(str(prod["Id"]), 0)
        if qte <= 0:
            continue
        sous_total = Decimal(str(prod["Prix"])) * qte
        lignes.append({**prod, "Quantite": qte, "SousTotal": sous_total})
        total += sous_total
    return lignes, total


def date_retrait_min():
    return date.today() + timedelta(days=BOUTIQUE["delai_jours"])

# ==========================================================================
# Gabarits
# ==========================================================================

@app.context_processor
def inject_globals():
    return {"boutique": BOUTIQUE, "client": client_connecte(), "nb_articles": nb_articles(),
            "csrf_token": csrf_token, "video_accueil": video_accueil,
            "epingle_accueil": epingle_accueil}


@app.template_filter("prix")
def format_prix(valeur):
    return f"{float(valeur):.2f}".replace(".", ",") + " " + BOUTIQUE["devise"]


@app.template_filter("image_src")
def image_src(valeur):
    """URL complète (https://…) ou nom de fichier placé dans static/images/."""
    if not valeur:
        return ""
    if valeur.startswith(("http://", "https://")):
        return valeur
    return url_for("static", filename="images/" + valeur)


@app.template_filter("statut_classe")
def statut_classe(statut):
    classes = {"En attente": "attente", "Confirmée": "confirmee", "Prête": "prete",
               "Retirée": "retiree", "Annulée": "annulee"}
    return classes.get(statut, "attente")


@app.template_filter("date_fr")
def date_fr(valeur):
    if not valeur:
        return ""
    return valeur.strftime("%d/%m/%Y")

# ==========================================================================
# Pages publiques
# ==========================================================================

@app.route("/")
def accueil():
    try:
        return render_template("index.html", vedettes=produits_vedettes(), erreur=None)
    except Exception as e:
        return render_template("index.html", vedettes=[], erreur=message_erreur(e))


@app.route("/carte")
def carte():
    try:
        categories = {}
        for ligne in catalogue():
            categories.setdefault(ligne["Categorie"], []).append(ligne)
        return render_template("carte.html", categories=categories, erreur=None)
    except Exception as e:
        return render_template("carte.html", categories={}, erreur=message_erreur(e))


@app.route("/a-propos")
def a_propos():
    return render_template("a_propos.html")


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "GET":
        return render_template("contact.html", form={}, erreur=None)
    form = {k: request.form.get(k, "").strip() for k in ("nom", "email", "message")}
    if not form["nom"] or not EMAIL_RE.match(form["email"]) or len(form["message"]) < 5:
        return render_template("contact.html", form=form,
                               erreur="Merci de remplir tous les champs avec une adresse e-mail valide.")
    try:
        enregistrer_message(form["nom"][:100], form["email"][:200], form["message"][:2000])
        flash("Merci ! Votre message a bien été envoyé.", "ok")
        return redirect(url_for("contact"))
    except Exception as e:
        return render_template("contact.html", form=form, erreur=message_erreur(e))

# ==========================================================================
# Panier & commande
# ==========================================================================

def _entier(valeur, defaut=0):
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return defaut


@app.route("/panier/ajouter", methods=["POST"])
def panier_ajouter():
    produit_id = _entier(request.form.get("produit_id"))
    quantite = _entier(request.form.get("quantite"), 1)
    if produit_id <= 0 or not 1 <= quantite <= BOUTIQUE["quantite_max"]:
        abort(400)
    p = panier()
    cle = str(produit_id)
    p[cle] = min(p.get(cle, 0) + quantite, BOUTIQUE["quantite_max"])
    session.modified = True
    flash("Produit ajouté au panier.", "ok")
    return redirect(chemin_sur(request.form.get("next")))


@app.route("/panier/modifier", methods=["POST"])
def panier_modifier():
    cle = str(_entier(request.form.get("produit_id")))
    quantite = _entier(request.form.get("quantite"))
    p = panier()
    if quantite <= 0:
        p.pop(cle, None)
    else:
        p[cle] = min(quantite, BOUTIQUE["quantite_max"])
    session.modified = True
    return redirect(url_for("panier_page"))


@app.route("/panier")
def panier_page():
    try:
        lignes, total = contenu_panier()
        erreur = None
    except Exception as e:
        lignes, total, erreur = [], 0, message_erreur(e)
    return render_template("panier.html", lignes=lignes, total=total, erreur=erreur,
                           date_min=date_retrait_min())


@app.route("/commande", methods=["POST"])
@connexion_requise
def commander():
    try:
        date_retrait = date.fromisoformat(request.form.get("date_retrait", ""))
    except ValueError:
        flash("Merci d'indiquer une date de retrait valide.", "erreur")
        return redirect(url_for("panier_page"))
    if date_retrait < date_retrait_min():
        flash(f"Les commandes se font au moins {BOUTIQUE['delai_jours']} jours à l'avance.", "erreur")
        return redirect(url_for("panier_page"))
    message = request.form.get("message", "").strip()[:2000]
    try:
        # Les prix viennent toujours de la base, jamais du navigateur
        lignes, total = contenu_panier()
        if not lignes:
            flash("Votre panier est vide.", "erreur")
            return redirect(url_for("panier_page"))
        numero = creer_commande(client_connecte()["id"], date_retrait, message, lignes, total)
    except Exception as e:
        flash(message_erreur(e), "erreur")
        return redirect(url_for("panier_page"))
    session["panier"] = {}
    flash(f"Merci ! Votre commande n° {numero} est enregistrée.", "ok")
    return redirect(url_for("mes_commandes"))

# ==========================================================================
# Comptes clients
# ==========================================================================

def _ouvrir_session(client_id, nom, admin=False):
    garder = session.get("panier", {})
    session.clear()  # nouvelle session après connexion (évite la fixation de session)
    session["client"] = {"id": client_id, "nom": nom, "admin": bool(admin)}
    session["panier"] = garder


@app.route("/inscription", methods=["GET", "POST"])
def inscription():
    suite = request.values.get("next", "")
    if request.method == "GET":
        return render_template("inscription.html", form={}, erreur=None, suite=suite)
    form = {k: request.form.get(k, "").strip() for k in ("nom", "email")}
    form["email"] = form["email"].lower()
    mdp = request.form.get("mot_de_passe", "")
    if not form["nom"] or not EMAIL_RE.match(form["email"]):
        erreur = "Merci d'indiquer votre nom et une adresse e-mail valide."
    elif len(mdp) < 8:
        erreur = "Le mot de passe doit contenir au moins 8 caractères."
    elif mdp != request.form.get("confirmation", ""):
        erreur = "Les deux mots de passe ne correspondent pas."
    else:
        erreur = None
    if erreur:
        return render_template("inscription.html", form=form, erreur=erreur, suite=suite)
    try:
        if client_par_email(form["email"]):
            return render_template("inscription.html", form=form, suite=suite,
                                   erreur="Un compte existe déjà avec cette adresse e-mail.")
        nouvel_id = creer_client(form["nom"][:100], form["email"][:200],
                                 generate_password_hash(mdp))
    except Exception as e:
        return render_template("inscription.html", form=form, erreur=message_erreur(e), suite=suite)
    _ouvrir_session(nouvel_id, form["nom"], est_admin({"Email": form["email"]}))
    flash("Bienvenue ! Votre compte est créé.", "ok")
    return redirect(chemin_sur(suite) if suite else url_for("mes_commandes"))


@app.route("/connexion", methods=["GET", "POST"])
def connexion_page():
    suite = request.values.get("next", "")
    if request.method == "GET":
        return render_template("connexion.html", email="", erreur=None, suite=suite)
    email = request.form.get("email", "").strip().lower()
    mdp = request.form.get("mot_de_passe", "")
    try:
        compte = client_par_email(email)
    except Exception as e:
        return render_template("connexion.html", email=email, erreur=message_erreur(e), suite=suite)
    if not compte or not check_password_hash(compte["MotDePasse"], mdp):
        return render_template("connexion.html", email=email, suite=suite,
                               erreur="E-mail ou mot de passe incorrect.")
    _ouvrir_session(compte["Id"], compte["Nom"], est_admin(compte))
    flash(f"Bonjour {compte['Nom']} !", "ok")
    return redirect(chemin_sur(suite) if suite else url_for("mes_commandes"))


@app.route("/deconnexion", methods=["POST"])
def deconnexion():
    session.clear()
    flash("Vous êtes déconnecté(e).", "info")
    return redirect(url_for("accueil"))


@app.route("/mes-commandes")
@connexion_requise
def mes_commandes():
    try:
        commandes = commandes_du_client(client_connecte()["id"])
        erreur = None
    except Exception as e:
        commandes, erreur = [], message_erreur(e)
    return render_template("mes_commandes.html", commandes=commandes, erreur=erreur)

# ==========================================================================
# Administration
# ==========================================================================

@app.route("/admin")
@admin_requis
def admin():
    statut = request.args.get("statut", "")
    if statut and statut not in STATUTS:
        statut = ""
    try:
        commandes = toutes_commandes(statut or None)
        compteurs = compte_par_statut()
        erreur = None
    except Exception as e:
        commandes, compteurs, erreur = [], {}, message_erreur(e)
    return render_template("admin.html", commandes=commandes, compteurs=compteurs,
                           statut_actif=statut, statuts=STATUTS, erreur=erreur)


@app.route("/admin/commandes/<int:commande_id>/statut", methods=["POST"])
@admin_requis
def admin_statut(commande_id):
    statut = request.form.get("statut", "")
    if statut not in STATUTS:
        abort(400)
    try:
        if changer_statut(commande_id, statut):
            flash(f"Commande n° {commande_id} : statut « {statut} ».", "ok")
        else:
            flash(f"Commande n° {commande_id} introuvable.", "erreur")
    except Exception as e:
        flash(message_erreur(e), "erreur")
    return redirect(url_for("admin", statut=request.form.get("filtre", "")) + f"#commande-{commande_id}")


@app.route("/admin/messages")
@admin_requis
def admin_messages():
    try:
        messages, erreur = messages_recents(), None
    except Exception as e:
        messages, erreur = [], message_erreur(e)
    return render_template("admin_messages.html", messages=messages, erreur=erreur)

# ==========================================================================
# Supervision
# ==========================================================================

@app.route("/sante")
def sante():
    """Point de contrôle simple : vérifie la connexion à la base."""
    try:
        nb = requete("SELECT COUNT(*) AS n FROM patisserie.Produits")[0]["n"]
        return {"statut": "ok", "base": "sqldb-techit-clients", "produits": nb}
    except Exception as e:
        return {"statut": "erreur", "detail": message_erreur(e)}, 503
