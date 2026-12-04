-- Schéma « patisserie » de la base sqldb-techit-clients
-- Créé automatiquement par app.py au premier lancement (script fourni pour la documentation).

IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = 'patisserie')
    EXEC('CREATE SCHEMA patisserie');
GO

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
    Emoji       NVARCHAR(10)  NOT NULL,
    Vedette     BIT NOT NULL DEFAULT 0,
    Disponible  BIT NOT NULL DEFAULT 1
);
GO

IF OBJECT_ID('patisserie.Messages', 'U') IS NULL
CREATE TABLE patisserie.Messages (
    Id        INT IDENTITY(1,1) PRIMARY KEY,
    Nom       NVARCHAR(100)  NOT NULL,
    Email     NVARCHAR(200)  NOT NULL,
    Message   NVARCHAR(2000) NOT NULL,
    DateEnvoi DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
GO

-- Requêtes utiles (Éditeur de requête du portail)
-- SELECT c.Nom AS Categorie, p.Nom, p.Prix, p.Unite
--   FROM patisserie.Produits p JOIN patisserie.Categories c ON c.Id = p.CategorieId
--   ORDER BY c.Ordre, p.Id;
-- SELECT * FROM patisserie.Messages ORDER BY DateEnvoi DESC;
-- UPDATE patisserie.Produits SET Prix = 48.00 WHERE Nom = N'Layer cake chocolat & framboise';
