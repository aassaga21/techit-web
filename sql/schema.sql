-- Schéma « patisserie » de la base sqldb-techit-clients
-- Créé automatiquement par app.py au premier lancement (script fourni pour la documentation).

IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = 'patisserie')
    EXEC('CREATE SCHEMA patisserie');
GO

-- Catalogue ---------------------------------------------------------------
IF OBJECT_ID('patisserie.Categories', 'U') IS NULL
CREATE TABLE patisserie.Categories (
    Id    INT IDENTITY(1,1) PRIMARY KEY,
    Nom   NVARCHAR(100) NOT NULL UNIQUE,
    Ordre INT NOT NULL DEFAULT 0
);
GO

IF OBJECT_ID('patisserie.Produits', 'U') IS NULL
CREATE TABLE patisserie.Produits (
    Id          INT IDENTITY(1,1) PRIMARY KEY,
    CategorieId INT NOT NULL REFERENCES patisserie.Categories(Id),
    Nom         NVARCHAR(150) NOT NULL,
    Description NVARCHAR(500) NOT NULL,
    Prix        DECIMAL(6,2)  NOT NULL,
    Unite       NVARCHAR(50)  NOT NULL,
    Emoji       NVARCHAR(10)  NOT NULL,          -- affiché si pas d'image
    Image       NVARCHAR(500) NULL,              -- URL https://… ou fichier de static/images/
    Vedette     BIT NOT NULL DEFAULT 0,
    Disponible  BIT NOT NULL DEFAULT 1
);
GO

-- Messages du formulaire Contact -------------------------------------------
IF OBJECT_ID('patisserie.Messages', 'U') IS NULL
CREATE TABLE patisserie.Messages (
    Id        INT IDENTITY(1,1) PRIMARY KEY,
    Nom       NVARCHAR(100)  NOT NULL,
    Email     NVARCHAR(200)  NOT NULL,
    Message   NVARCHAR(2000) NOT NULL,
    DateEnvoi DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
GO

-- Comptes clients & commandes ---------------------------------------------
IF OBJECT_ID('patisserie.Clients', 'U') IS NULL
CREATE TABLE patisserie.Clients (
    Id           INT IDENTITY(1,1) PRIMARY KEY,
    Nom          NVARCHAR(100) NOT NULL,
    Email        NVARCHAR(200) NOT NULL UNIQUE,
    MotDePasse   NVARCHAR(255) NOT NULL,         -- hachage scrypt (werkzeug), jamais en clair
    EstAdmin     BIT NOT NULL DEFAULT 0,         -- accès à la page /admin
    DateCreation DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
GO

IF OBJECT_ID('patisserie.Commandes', 'U') IS NULL
CREATE TABLE patisserie.Commandes (
    Id           INT IDENTITY(1,1) PRIMARY KEY,
    ClientId     INT NOT NULL REFERENCES patisserie.Clients(Id),
    DateCommande DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    DateRetrait  DATE NOT NULL,
    Message      NVARCHAR(2000) NULL,
    Total        DECIMAL(8,2) NOT NULL,
    Statut       NVARCHAR(30) NOT NULL DEFAULT N'En attente'  -- En attente / Confirmée / Prête / Retirée / Annulée
);
GO

IF OBJECT_ID('patisserie.LignesCommande', 'U') IS NULL
CREATE TABLE patisserie.LignesCommande (
    Id           INT IDENTITY(1,1) PRIMARY KEY,
    CommandeId   INT NOT NULL REFERENCES patisserie.Commandes(Id),
    ProduitId    INT NOT NULL REFERENCES patisserie.Produits(Id),
    NomProduit   NVARCHAR(150) NOT NULL,         -- copie au moment de la commande
    PrixUnitaire DECIMAL(6,2)  NOT NULL,         -- prix figé au moment de la commande
    Quantite     INT NOT NULL CHECK (Quantite BETWEEN 1 AND 20)
);
GO

-- Requêtes utiles (Éditeur de requête du portail) ---------------------------
-- Ajouter une photo :
-- UPDATE patisserie.Produits SET Image = N'https://…/layer-cake.jpg' WHERE Nom = N'Layer cake chocolat & framboise';
-- Voir les commandes :
-- SELECT c.Id, cl.Nom, cl.Email, c.DateRetrait, c.Total, c.Statut, c.Message
--   FROM patisserie.Commandes c JOIN patisserie.Clients cl ON cl.Id = c.ClientId ORDER BY c.DateCommande DESC;
-- Détail d'une commande :
-- SELECT NomProduit, Quantite, PrixUnitaire FROM patisserie.LignesCommande WHERE CommandeId = 1;
-- Donner le rôle admin à un compte (alternative au paramètre ADMIN_EMAILS) :
-- UPDATE patisserie.Clients SET EstAdmin = 1 WHERE Email = N'alexandra.assaga@git.swiss';
-- Changer le statut :
-- UPDATE patisserie.Commandes SET Statut = N'Prête' WHERE Id = 1;
