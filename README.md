# TP 1 – Migration de l'infrastructure « Tech IT » vers Microsoft Azure

> **Auteure** : Alexandra Assaga – Bachelor 3 Systèmes & Réseaux (Cloud, Réseau et Automatisation), Geneva Institute of Technology
> **Initiales** : `aa` – **Région** : Sweden Central – **Contrainte** : FinOps (offres gratuites ou à coût minimal)

🌐 **Application en ligne** : https://app-techit-web-aa-bth8h4dta0b8arb3.swedencentral-01.azurewebsites.net

---

## Sommaire

1. [Architecture](#architecture)
2. [Ressources déployées](#ressources-déployées)
3. [Étape 1 – Gouvernance & FinOps](#étape-1--gouvernance--finops)
4. [Étape 2 – Réseau virtuel (VNet)](#étape-2--réseau-virtuel-vnet)
5. [Étape 3 – Base de données Azure SQL](#étape-3--base-de-données-azure-sql)
6. [Étape 4 – Application web (App Service)](#étape-4--application-web-app-service)
7. [Site vitrine pâtisserie & gestion du catalogue](#site-vitrine-pâtisserie--gestion-du-catalogue)
8. [Étape 5 – Réseau interne (VMs)](#étape-5--réseau-interne-vms)
9. [Étape 6 – Sécurisation (NSG & pare-feu SQL)](#étape-6--sécurisation-nsg--pare-feu-sql)
10. [Étape 7 – Supervision & clôture FinOps](#étape-7--supervision--clôture-finops)
11. [Écarts par rapport à l'énoncé](#écarts-par-rapport-à-lénoncé)
12. [Retour d'expérience](#retour-dexpérience)
13. [Structure du dépôt](#structure-du-dépôt)

---

## Architecture

```mermaid
flowchart LR
    user([Utilisateur Internet]) -- HTTPS --> app

    subgraph rg[rg-techit-prod-aa · Sweden Central]
        app[App Service F1<br/>app-techit-web-aa<br/>Site pâtisserie Flask<br/>catalogue · panier · comptes · admin]

        subgraph vnet[vnet-techit-prod-aa · 10.0.0.0/16]
            subgraph pub[snet-public · 10.0.1.0/24]
                jb[(réservé Jumpbox)]
            end
            subgraph priv[snet-private · 10.0.2.0/24<br/>NSG nsg-techit-private-aa<br/>Service Endpoint Microsoft.Sql]
                vm1[vm-techit-int01<br/>10.0.2.4]
                vm2[vm-techit-int02<br/>10.0.2.5]
            end
        end

        sql[(Azure SQL<br/>sql-techit-prod-aa<br/>sqldb-techit-clients<br/>Free offer · Serverless)]
        mon[Azure Monitor<br/>dash-techit-prod-aa<br/>2 alertes + ag-techit-email-aa]
    end

    admin([Administratrice]) -- HTTPS portail --> bastion[Azure Bastion<br/>Developer · gratuit]
    bastion -- SSH 22 --> vm1
    vm1 <-- ICMP / SSH --> vm2
    vm1 -- TCP 1433 via Service Endpoint --> sql
    app -- TCP 1433 · IP sortantes autorisées --> sql
    gh[GitHub aassaga21/techit-web] -- GitHub Actions OIDC --> app
    mon -.-> app
    mon -.-> sql
```

---

## Ressources déployées

| Ressource | Nom | Offre / Taille | Coût estimé |
|-----------|-----|----------------|-------------|
| Groupe de ressources | `rg-techit-prod-aa` | — | — |
| Réseau virtuel | `vnet-techit-prod-aa` (10.0.0.0/16) | — | Gratuit |
| Sous-réseaux | `snet-public` (10.0.1.0/24), `snet-private` (10.0.2.0/24) | — | Gratuit |
| NSG | `nsg-techit-private-aa` | — | Gratuit |
| Serveur SQL logique | `sql-techit-prod-aa` | — | Gratuit |
| Base SQL | `sqldb-techit-clients` | Free offer, Usage général Serverless Gen5 | **0 $** (auto-pause à la limite) |
| Plan App Service | `ASP-rgtechitprodaa-b7cd` | **F1 Gratuit** (Linux) | **0 $** |
| Web App | `app-techit-web-aa` | Python 3.12 – site pâtisserie Flask | **0 $** |
| VMs | `vm-techit-int01`, `vm-techit-int02` | Standard_B2ats_v2, SSD Standard | ~7 $/mois chacune (24h/24) |
| Accès admin | Azure Bastion **Developer** | Partagé | **Gratuit** |
| Groupe d'actions | `ag-techit-email-aa` | E-mail | Gratuit |
| Règles d'alerte | `alert-sql-cpu-80`, `alert-app-http5xx` | Métriques | ~0,10 $/mois chacune |
| Tableau de bord | `dash-techit-prod-aa` | Partagé | Gratuit |

---

## Étape 1 – Gouvernance & FinOps

- Groupe de ressources **`rg-techit-prod-aa`** en **Sweden Central**.
- Étiquettes : `Environnement: Production`, `Client: TechIT`, `Proprietaire: Alexandra Assaga`.
<img width="800" height="371" alt="image" src="https://github.com/user-attachments/assets/cb7e9f2e-622c-4a89-b2f6-6ad6c58e1041" />
<img width="800" height="371" alt="image" src="https://github.com/user-attachments/assets/62c84e02-0212-4af9-91b6-3bc741a1acf2" />
<img width="800" height="370" alt="image" src="https://github.com/user-attachments/assets/d7f6d7f6-5280-4902-89a4-568db31e47ca" />
<img width="800" height="373" alt="image" src="https://github.com/user-attachments/assets/4600a5a2-3786-40e3-ab9f-194651181d5a" />
<img width="800" height="369" alt="image" src="https://github.com/user-attachments/assets/1337b07e-7cda-42df-8336-8b48e27ac3f9" />

### Alerte de budget (Cost Management)

Budget existant `budget_mensuel_50_euro_cours_azure` (50 USD/mois – la devise du compte de facturation est l'USD), complété par une alerte précoce :

| Type | % du budget | Montant | Rôle |
|------|-------------|---------|------|
| Coût réel | **20 %** | **10 $US** | Alerte précoce (≈ 10 € demandés par l'énoncé) |
| Coût réel | 80 % | 40 $US | Proche de la limite |
| Coût prévu | 100 % | 50 $US | Prévision de dépassement |

<img width="1906" height="885" alt="image" src="https://github.com/user-attachments/assets/a98feb0d-2f38-42e7-9118-5b2350456227" />
<img width="1906" height="883" alt="image" src="https://github.com/user-attachments/assets/57fec4ef-cf5c-4ff8-96f3-04782648d843" />
<img width="1906" height="887" alt="image" src="https://github.com/user-attachments/assets/bc5defe6-c03b-494c-9290-b9ff978eedcd" />
<img width="1902" height="886" alt="image" src="https://github.com/user-attachments/assets/76064d01-96af-4db0-a1f8-4017241fdde1" />
<img width="1906" height="576" alt="image" src="https://github.com/user-attachments/assets/67a84d22-026e-4591-aa19-fdbaaeccd24b" />
<img width="1906" height="880" alt="image" src="https://github.com/user-attachments/assets/61b0bf1e-1747-47d1-b52f-ac891cd9c055" />
<img width="1901" height="885" alt="image" src="https://github.com/user-attachments/assets/da0e4bde-0f2b-4e12-af87-7b35eb01a818" />
<img width="1906" height="890" alt="image" src="https://github.com/user-attachments/assets/fd88f7e1-c64e-4774-b47e-b54c4e0889ac" />


> Un budget ne bloque pas les ressources : il envoie uniquement des notifications. Les données de coût ont un délai de plusieurs heures.

---

## Étape 2 – Réseau virtuel (VNet)

| Paramètre | Valeur |
|-----------|--------|
| VNet | `vnet-techit-prod-aa` – `10.0.0.0/16` |
| `snet-public` | `10.0.1.0/24` – ressources exposées / Jumpbox – sortie Internet autorisée |
| `snet-private` | `10.0.2.0/24` – serveurs internes – **sous-réseau privé** (`defaultOutboundAccess: false`) |

- Chiffrement VNet, Azure Bastion (Basic) et Pare-feu Azure **non activés** à la création (services payants).
- Le sous-réseau `default` a été renommé en `snet-public`.

<img width="1906" height="885" alt="image" src="https://github.com/user-attachments/assets/c5fa1503-3a66-475b-9e1c-185b991e54ae" />
<img width="1906" height="883" alt="image" src="https://github.com/user-attachments/assets/d4e8a241-bfa8-485f-a455-55811a6476e5" />
<img width="1906" height="883" alt="image" src="https://github.com/user-attachments/assets/1190f0dd-9232-47b1-8329-1e29647b8db4" />
<img width="1906" height="886" alt="image" src="https://github.com/user-attachments/assets/c4439b77-ccb0-42d7-b1e0-66a7682cd2f9" />
<img width="1906" height="881" alt="image" src="https://github.com/user-attachments/assets/8912788a-886f-4f07-97a9-db4b5bd22cc0" />
<img width="1906" height="883" alt="image" src="https://github.com/user-attachments/assets/74294b7d-37e5-4abc-b8fd-51066b7453e0" />
<img width="1906" height="891" alt="image" src="https://github.com/user-attachments/assets/0aeac91f-8dbf-47d3-871f-bbb87461dfaa" />
<img width="1906" height="884" alt="image" src="https://github.com/user-attachments/assets/f8f996cd-5309-496f-90a9-9495584cb055" />

---

## Étape 3 – Base de données Azure SQL

| Paramètre | Valeur |
|-----------|--------|
| Serveur | `sql-techit-prod-aa.database.windows.net` – authentification SQL (`sqladmin`) |
| Base | `sqldb-techit-clients` |
| Offre | **Free SQL Database offer** – 100 000 s vCore, 32 Go données, 32 Go sauvegarde / mois |
| Calcul | Usage général – Serverless Gen5, 2 vCores |
| Limite gratuite atteinte | **Auto-pause jusqu'au mois suivant** (aucune facturation) |
| Sauvegardes | LRS |
| TLS minimal | 1.2 |
| Defender pour SQL | Non (15 $/serveur/mois après l'essai) |

**Migration simulée** : chargement de la base d'exemple **AdventureWorksLT** à la création (*Paramètres supplémentaires → Utiliser des données existantes → Exemple*), plutôt qu'un import `.bacpac` qui aurait nécessité un compte de stockage.

<img width="1906" height="880" alt="image" src="https://github.com/user-attachments/assets/148c99ca-0c30-4efb-944c-aad8ce21dd5f" />
<img width="1906" height="891" alt="image" src="https://github.com/user-attachments/assets/bb8fcad7-d083-4238-bdbf-12d710b3084d" />
<img width="1906" height="809" alt="image" src="https://github.com/user-attachments/assets/24bbd9d0-322f-423f-8403-5d74dbf738c3" />
<img width="1906" height="408" alt="image" src="https://github.com/user-attachments/assets/b737008c-e18b-4427-a1a2-02bfa1398d16" />
<img width="1906" height="884" alt="image" src="https://github.com/user-attachments/assets/0a4d5b99-c0a0-4d58-b232-e9187f372230" />
<img width="1906" height="718" alt="image" src="https://github.com/user-attachments/assets/f37407ed-cd2f-480e-b4ec-efd6e013b6ac" />
<img width="1906" height="887" alt="image" src="https://github.com/user-attachments/assets/93ebd212-ac06-41fa-b5be-55eb8776a166" />
<img width="1906" height="881" alt="image" src="https://github.com/user-attachments/assets/8a1011dc-af95-44bf-b48f-07cba1c1018a" />
<img width="1906" height="886" alt="image" src="https://github.com/user-attachments/assets/ae71a519-cc27-4635-8b76-567f0a6bc087" />
<img width="1906" height="815" alt="image" src="https://github.com/user-attachments/assets/709162d0-6239-4a89-9316-1efda7104163" />
<img width="1905" height="885" alt="image" src="https://github.com/user-attachments/assets/a690dade-50bf-4ce3-b447-9da824bdd56a" />
<img width="1906" height="885" alt="image" src="https://github.com/user-attachments/assets/b0cff456-b63c-45ec-997d-fd9d6943041d" />
<img width="1906" height="887" alt="image" src="https://github.com/user-attachments/assets/418db56d-065e-4d19-a018-31c6f1f38903" />
<img width="1906" height="883" alt="image" src="https://github.com/user-attachments/assets/bac44423-abf4-46d6-abae-3e3f23863c07" />
<img width="1906" height="883" alt="image" src="https://github.com/user-attachments/assets/37bfaf7c-ebf9-498b-a3ed-29cbb6be3ed6" />


**Vérification** (Éditeur de requête) :

```sql
SELECT TOP 10 CustomerID, FirstName, LastName, CompanyName, EmailAddress
FROM SalesLT.Customer;
```

<img width="1906" height="887" alt="image" src="https://github.com/user-attachments/assets/f02c8d6d-18b0-4591-8c17-9d17c306aa9b" />
<img width="1906" height="893" alt="image" src="https://github.com/user-attachments/assets/42ba0d25-9024-43f1-8f85-65b72461d78d" />
<img width="1906" height="881" alt="image" src="https://github.com/user-attachments/assets/1284a0b3-d50e-4fea-a4a5-85e63fcde74c" />
<img width="1906" height="883" alt="image" src="https://github.com/user-attachments/assets/22484d9f-7805-4a9b-b866-b890a2d04984" />

Résultat attendu: 10 lignes retournées.

---

## Étape 4 – Application web (App Service)

### Création

| Paramètre | Valeur |
|-----------|--------|
| Web App | `app-techit-web-aa` – Code – **Python 3.12** – Linux – Sweden Central |
| Plan | **Gratuit F1** |
| Application Insights / Defender | Non (facturés) |
| Authentification de base | Désactivée |

<img width="1906" height="887" alt="image" src="https://github.com/user-attachments/assets/28fa94c0-a4ac-401d-a189-ccb6e99ef470" />
<img width="1906" height="816" alt="image" src="https://github.com/user-attachments/assets/0fe0d0c9-27eb-48a1-9b1e-a4f3391305ca" />
<img width="1906" height="812" alt="image" src="https://github.com/user-attachments/assets/80685ce5-6ba7-4894-b165-1eeaa45cb0aa" />
<img width="1905" height="885" alt="image" src="https://github.com/user-attachments/assets/640a6f0f-56b5-4bef-bdf3-a4895afd4873" />
<img width="1906" height="879" alt="image" src="https://github.com/user-attachments/assets/349d9020-4909-4db2-b22b-0eb4af244460" />
<img width="1568" height="732" alt="image" src="https://github.com/user-attachments/assets/54329157-a119-4921-9e19-f05e758dc763" />
<img width="1906" height="880" alt="image" src="https://github.com/user-attachments/assets/14691a18-4acb-48e8-95fb-91f3871c97ca" />
<img width="1906" height="882" alt="image" src="https://github.com/user-attachments/assets/41a86a90-61ec-4d78-b025-32b62f17a5ad" />
<img width="1906" height="878" alt="image" src="https://github.com/user-attachments/assets/4ca20431-cf5d-436b-a741-4e70fc3b992c" />
<img width="1906" height="878" alt="image" src="https://github.com/user-attachments/assets/17ee27a8-926c-4ac3-bf56-d4738c442f49" />


> Attention: **Nom d'hôte par défaut unique** : Azure active désormais d'office cette option. L'URL est donc `app-techit-web-aa-bth8h4dta0b8arb3.swedencentral-01.azurewebsites.net` et non `app-techit-web-aa.azurewebsites.net`.

<img width="1906" height="885" alt="image" src="https://github.com/user-attachments/assets/b053c5fc-3495-488d-a333-7c6e4b7e1ae4" />

### Déploiement continu (GitHub Actions)

- Dépôt : `aassaga21/techit-web`, branche `main`.
- App Service → **Centre de déploiement** → GitHub → **Identité affectée par l'utilisateur** (fédération OIDC, aucun secret stocké).
- Azure génère `.github/workflows/main_app-techit-web-aa.yml` : chaque `push` sur `main` reconstruit et redéploie l'application.

### Chaîne de connexion

App Service → **Variables d'environnement** → **Chaînes de connexion** :

| Nom | Type | Valeur |
|-----|------|--------|
| `TechitDb` | SQLAzure | `Server=tcp:sql-techit-prod-aa.database.windows.net,1433;Initial Catalog=sqldb-techit-clients;User ID=sqladmin;Password=********;Encrypt=True;TrustServerCertificate=False;Connection Timeout=30;` |

L'application la lit via la variable `SQLAZURECONNSTR_TechitDb` – **aucun mot de passe dans le code**.

✅ Première version : page *« Connexion à sqldb-techit-clients réussie – 10 clients affichés »* (table `SalesLT.Customer`) en HTTPS.

---

## Site vitrine pâtisserie & gestion du catalogue

L'application de démonstration a ensuite été remplacée par un **site de pâtisserie maison avec commande en ligne** (« Les Douceurs d'Alex », Saint-Julien-en-Genevois & Genève), connecté à la même base `sqldb-techit-clients`.

### Pages du site

| Page | Accès | Interaction avec la base |
|------|-------|--------------------------|
| **Accueil** `/` | Public | Lecture des produits mis en avant (`Vedette = 1`) + widget Pinterest |
| **Notre carte** `/carte` | Public | Lecture du catalogue (16 produits, 4 catégories) avec photos |
| **À propos** `/a-propos` | Public | — |
| **Contact** `/contact` | Public | **Écriture** dans `patisserie.Messages` |
| **Panier** `/panier` | Public | Prix relus en base ; quantités, date de retrait (48 h min.) et message |
| **Inscription / Connexion** | Public | **Écriture / lecture** dans `patisserie.Clients` (mot de passe haché) |
| **Mes commandes** `/mes-commandes` | Client connecté | Historique lu dans `Commandes` + `LignesCommande` |
| **Administration** `/admin` | Admin | Liste des commandes, filtre et **changement de statut** |
| **Messages** `/admin/messages` | Admin | Lecture de `patisserie.Messages` |
| **Santé** `/sante` | Public | Contrôle technique : `{"statut": "ok", "produits": 16}` |

Parcours d'une commande : le client ajoute des produits à son **panier**, se connecte, choisit une **date de retrait** et écrit un **message** (ex. « Joyeux anniversaire Tom »). La commande est créée « En attente ». Dans **Administration**, je la passe en *Confirmée → Prête → Retirée* (ou *Annulée*) ; le client voit le nouveau statut dans **Mes commandes**.

### Paramètres de l'App Service

Tous les secrets et réglages sont dans **App Service → Variables d'environnement** : **aucun secret dans le code ni sur GitHub**.

| Nom | Type | Rôle |
|-----|------|------|
| `TechitDb` | Chaîne de connexion (SQLAzure) | Accès à la base (lu via `SQLAZURECONNSTR_TechitDb`) |
| `SECRET_KEY` | Paramètre d'application | Signe le cookie de session (connexion, panier). Valeur aléatoire, **jamais publiée** |
| `ADMIN_EMAILS` | Paramètre d'application | Adresse(s) qui obtiennent le rôle admin à l'inscription |
| `SHOP_NAME` | Paramètre d'application *(optionnel)* | Nom de la boutique affiché |
| `PINTEREST_PIN` | Paramètre d'application *(optionnel)* | Numéro de l'épingle affichée sur l'accueil (`0` pour la masquer) |
| `HERO_VIDEO` | Paramètre d'application *(optionnel)* | Lien `https://…mp4` d'une vidéo de fond pour l'accueil |

### Les tables de la base (schéma `patisserie`)

Au premier lancement, `app.py` crée automatiquement le schéma **`patisserie`** et ses tables, puis insère le catalogue initial. Le script équivalent est fourni dans [`sql/schema.sql`](sql/schema.sql). Les données AdventureWorksLT (schéma `SalesLT`) restent intactes.

```mermaid
erDiagram
    Categories ||--o{ Produits : contient
    Clients ||--o{ Commandes : passe
    Commandes ||--|{ LignesCommande : contient
    Produits ||--o{ LignesCommande : "est commande dans"
    Categories {
        int Id PK
        nvarchar Nom
        int Ordre
    }
    Produits {
        int Id PK
        int CategorieId FK
        nvarchar Nom
        decimal Prix
        nvarchar Image
        bit Vedette
        bit Disponible
    }
    Clients {
        int Id PK
        nvarchar Email UK
        nvarchar MotDePasse
        bit EstAdmin
    }
    Commandes {
        int Id PK
        int ClientId FK
        date DateRetrait
        nvarchar Message
        decimal Total
        nvarchar Statut
    }
    LignesCommande {
        int Id PK
        int CommandeId FK
        int ProduitId FK
        decimal PrixUnitaire
        int Quantite
    }
    Messages {
        int Id PK
        nvarchar Email
        nvarchar Message
    }
```

| Table | Contenu |
|-------|---------|
| `Categories` | Gâteaux, Desserts à la cuillère, Crêpes, Cookies (avec ordre d'affichage) |
| `Produits` | 16 produits : nom, description, prix, unité, photo (`Image` = lien URL), vedette, disponible |
| `Clients` | Comptes : nom, e-mail unique, mot de passe **haché**, rôle `EstAdmin` |
| `Commandes` | Une ligne par commande : client, date de retrait, message, total, statut |
| `LignesCommande` | Détail des produits commandés (nom et prix **figés** au moment de la commande) |
| `Messages` | Messages envoyés depuis la page Contact |

### Le catalogue est piloté par la base

Le site **ne stocke aucun produit dans son code** : à chaque visite, il interroge la base. Un produit ajouté, modifié ou masqué dans `patisserie.Produits` est visible **immédiatement** sur **Notre carte**, sans redéploiement.

**Les photos** sont de simples liens enregistrés dans la colonne `Image`. Il faut le **lien direct de l'image** (clic droit → *Copier l'adresse de l'image*), qui commence par `https://i.pinimg.com/…` ou `https://images.pexels.com/…`, et **non** l'adresse de la page (`https://fr.pinterest.com/pin/…`). Sans photo, l'emoji du produit s'affiche.

**Ajouter et modifier** (Éditeur de requête de `sqldb-techit-clients`) :

```sql
-- Ajouter un produit
INSERT INTO patisserie.Produits (CategorieId, Nom, Description, Prix, Unite, Emoji, Image, Vedette, Disponible)
SELECT Id, N'Cheesecake vanille', N'Base biscuitée, crème onctueuse à la vanille.', 36.00,
       N'8 parts', N'🍰', NULL, 0, 1
FROM patisserie.Categories WHERE Nom = N'Gâteaux';

-- Ajouter sa photo (lien direct de l'image)
UPDATE patisserie.Produits SET Image = N'https://i.pinimg.com/....jpg' WHERE Id = 17;

-- Changer un prix
UPDATE patisserie.Produits SET Prix = 48.00 WHERE Id = 1;

-- Mettre en avant sur l'accueil / retirer de la carte / remettre en vente
UPDATE patisserie.Produits SET Vedette = 1 WHERE Id = 11;
UPDATE patisserie.Produits SET Disponible = 0 WHERE Id = 17;
UPDATE patisserie.Produits SET Disponible = 1 WHERE Id = 17;

-- Valider une commande (équivalent du bouton de la page Administration)
UPDATE patisserie.Commandes SET Statut = N'Confirmée' WHERE Id = 1;
```

**Vérifier** :

```sql
-- Nombre de produits par catégorie (4 partout)
SELECT c.Nom AS Categorie, COUNT(p.Id) AS NbProduits
FROM patisserie.Categories c
LEFT JOIN patisserie.Produits p ON p.CategorieId = c.Id AND p.Disponible = 1
GROUP BY c.Nom, c.Ordre ORDER BY c.Ordre;

-- Catalogue complet, tel qu'il apparaît sur « Notre carte »
SELECT p.Id, c.Nom AS Categorie, p.Nom, p.Prix, p.Vedette, p.Disponible,
       CASE WHEN p.Image IS NULL THEN 'non' ELSE 'oui' END AS APhoto
FROM patisserie.Produits p JOIN patisserie.Categories c ON c.Id = p.CategorieId
ORDER BY c.Ordre, p.Id;

-- Clients inscrits (sans le mot de passe)
SELECT Id, Nom, Email, EstAdmin, DateCreation FROM patisserie.Clients ORDER BY DateCreation DESC;

-- Commandes avec leur client, puis détail d'une commande
SELECT co.Id, cl.Nom AS Client, co.DateCommande, co.DateRetrait, co.Total, co.Statut
FROM patisserie.Commandes co JOIN patisserie.Clients cl ON cl.Id = co.ClientId
ORDER BY co.DateCommande DESC;

SELECT NomProduit, PrixUnitaire, Quantite, PrixUnitaire * Quantite AS SousTotal
FROM patisserie.LignesCommande WHERE CommandeId = 1;

-- Messages reçus via la page Contact
SELECT Id, Nom, Email, LEFT(Message, 80) AS Apercu, DateEnvoi
FROM patisserie.Messages ORDER BY DateEnvoi DESC;
```

> Le préfixe `N` devant les textes (`N'…'`) est nécessaire pour les accents et les emojis (type `NVARCHAR`). Une apostrophe dans un texte s'écrit en double : `N'd''un caramel'`.

> ⚠️ Toujours mettre un `WHERE Id = …` sur un `UPDATE`, sinon la modification s'applique à tous les produits.

> ⚠️ **Pare-feu** : la règle d'IP client a été supprimée à l'étape 6. Pour utiliser l'Éditeur de requête, l'ajouter temporairement : **sql-techit-prod-aa** → **Mise en réseau** → **+ Ajouter l'adresse IPv4 de votre client** → **Enregistrer**, puis la supprimer après usage.

### Sécurité applicative

| Mesure | Détail |
|--------|--------|
| Mots de passe | Hachés avec `werkzeug` (scrypt), jamais stockés en clair |
| Session | Cookie signé par `SECRET_KEY`, `HttpOnly`, `SameSite=Lax`, `Secure` en HTTPS |
| Formulaires | Jeton **CSRF** vérifié sur chaque `POST` |
| Prix | Toujours **relus en base** au moment de la commande (le client ne peut pas modifier un prix) |
| Rôle admin | Revérifié **en base** à chaque accès à `/admin` (403 sinon) |
| Redirections | Uniquement vers des chemins internes du site (pas de redirection ouverte) |
| Requêtes SQL | Toutes paramétrées (pas d'injection SQL) |

### Accueil : widget Pinterest

Une vidéo Pinterest est intégrée à droite de l'accueil grâce au **code d'intégration officiel** (`assets.pinterest.com/ext/embed.html?id=…`). Le cadre est réduit à 90 % et coupé en bas pour masquer le bandeau titre/auteur. Crédit vidéo : *Create Agency* via Pinterest.

### Démonstration (soutenance)

1. Ouvrir le site une première fois **avant** la soutenance pour réveiller la base serverless.
2. Montrer **Notre carte** (16 produits avec photos lus dans Azure SQL).
3. Passer une commande avec un compte client (navigation privée).
4. La valider dans **Administration**, puis montrer le statut « Confirmée » côté client.
5. Ajouter un produit en SQL, actualiser **Notre carte** : il apparaît sans redéploiement. Le retirer ensuite avec `Disponible = 0`.

---

## Étape 5 – Réseau interne (VMs)

### Machines virtuelles

| Paramètre | `vm-techit-int01` (portail) | `vm-techit-int02` (CLI) |
|-----------|-----------------------------|-------------------------|
| Image | Ubuntu Server 24.04 LTS x64 Gen2 | idem |
| Taille | **Standard_B2ats_v2** (2 vCPU, 1 Gio) | idem |
| Sous-réseau | `snet-private` | `snet-private` |
| IP privée | `10.0.2.4` | `10.0.2.5` |
| IP publique / ports publics | **Aucune** | **Aucune** |
| Disque | SSD Standard, supprimé avec la VM | idem |
| Arrêt automatique | 23:00 (Paris) + notification e-mail | idem |

```bash
az vm create \
  --resource-group rg-techit-prod-aa --name vm-techit-int02 \
  --location swedencentral --zone 1 \
  --image Ubuntu2404 --size Standard_B2ats_v2 --security-type Standard \
  --admin-username azureuser --authentication-type password \
  --vnet-name vnet-techit-prod-aa --subnet snet-private \
  --public-ip-address "" --nsg-rule NONE \
  --storage-sku StandardSSD_LRS \
  --os-disk-delete-option Delete --nic-delete-option Delete

az vm auto-shutdown -g rg-techit-prod-aa -n vm-techit-int02 \
  --time 2200 --email alexandra.assaga@git.swiss
```

### Administration sécurisée : Azure Bastion Developer

La création d'une Jumpbox dans `snet-public` a échoué :

```
QuotaExceeded: Total Regional Cores quota — swedencentral, Current Limit: 4, Current Usage: 4, Additional Required: 2
```

Solution retenue : **Azure Bastion Developer** – gratuit, ne consomme aucun vCPU, aucune IP publique ni port SSH exposé (accès HTTPS via le portail, une connexion à la fois).

### Tests de connectivité

| Test | Commande (depuis int01) | Résultat |
|------|-------------------------|----------|
| ICMP int01 → int02 | `ping -c 4 10.0.2.5` | ✅ 0 % packet loss |
| TCP 1433 → Azure SQL | `nc -zv -w 10 sql-techit-prod-aa.database.windows.net 1433` | ❌ `timed out` (avant étape 6) |

Le DNS résout bien (`51.12.46.32`) mais la connexion est bloquée : sous-réseau privé sans sortie Internet + pare-feu SQL. Résolu à l'étape 6.

---

## Étape 6 – Sécurisation (NSG & pare-feu SQL)

### NSG `nsg-techit-private-aa` associé à `snet-private`

La règle par défaut `AllowVnetInBound` autorise **tout** le trafic du VNet : elle est neutralisée par un refus explicite à la priorité 4000.

| Priorité | Nom | Port | Source | Action |
|----------|-----|------|--------|--------|
| 100 | Allow-SSH-Bastion | TCP 22 | 168.63.129.16 (Bastion Developer) | Allow |
| 110 | Allow-SSH-snet-public | TCP 22 | 10.0.1.0/24 | Allow |
| 120 | Allow-SSH-Internal | TCP 22 | 10.0.2.0/24 | Allow |
| 130 | Allow-ICMP-Internal | ICMP | 10.0.2.0/24 | Allow |
| 4000 | Deny-All-Inbound | * | * | **Deny** |

```bash
RG=rg-techit-prod-aa
NSG=nsg-techit-private-aa

az network nsg rule create -g $RG --nsg-name $NSG -n Allow-SSH-Bastion \
  --priority 100 --direction Inbound --access Allow --protocol Tcp \
  --source-address-prefixes 168.63.129.16 --destination-port-ranges 22

az network nsg rule create -g $RG --nsg-name $NSG -n Allow-SSH-snet-public \
  --priority 110 --direction Inbound --access Allow --protocol Tcp \
  --source-address-prefixes 10.0.1.0/24 --destination-port-ranges 22

az network nsg rule create -g $RG --nsg-name $NSG -n Allow-SSH-Internal \
  --priority 120 --direction Inbound --access Allow --protocol Tcp \
  --source-address-prefixes 10.0.2.0/24 --destination-port-ranges 22

az network nsg rule create -g $RG --nsg-name $NSG -n Allow-ICMP-Internal \
  --priority 130 --direction Inbound --access Allow --protocol Icmp \
  --source-address-prefixes 10.0.2.0/24 --destination-port-ranges '*'

az network nsg rule create -g $RG --nsg-name $NSG -n Deny-All-Inbound \
  --priority 4000 --direction Inbound --access Deny --protocol '*' \
  --source-address-prefixes '*' --destination-port-ranges '*'
```

**Validation** :

| Test | Règle | Résultat |
|------|-------|----------|
| Connexion Bastion → int01 | 100 | ✅ connecté |
| `ping -c 4 10.0.2.5` | 130 | ✅ 0 % packet loss |
| `nc -zv -w 5 10.0.2.5 22` | 120 | ✅ succeeded |
| `nc -zv -w 5 10.0.2.5 80` | 4000 | ✅ timed out (bloqué) |

### Sécurité Azure SQL

**1. Service Endpoint `Microsoft.Sql` + règle de réseau virtuel**

```bash
az network vnet subnet update -g rg-techit-prod-aa \
  --vnet-name vnet-techit-prod-aa --name snet-private \
  --service-endpoints Microsoft.Sql

az sql server vnet-rule create -g rg-techit-prod-aa \
  --server sql-techit-prod-aa --name allow-snet-private \
  --vnet-name vnet-techit-prod-aa --subnet snet-private
```

| Test `nc -zv -w 10 sql-techit-prod-aa.database.windows.net 1433` | Résultat |
|-------------------------------------------------------------------|----------|
| Avant | ❌ timed out |
| Après | ✅ `Connection to sql-techit-prod-aa.database.windows.net (51.12.46.32) 1433 port [tcp/ms-sql-s] succeeded!` |

**2. Restriction de l'App Service à ses IP sortantes**

En F1, pas d'intégration VNet possible : l'exception « Autoriser les services Azure » (ouverte à **toutes** les ressources Azure, tous clients confondus) est remplacée par les 31 IP sortantes de l'application.

```bash
for ip in $(az webapp show -g rg-techit-prod-aa -n app-techit-web-aa \
  --query possibleOutboundIpAddresses -o tsv | tr ',' '\n' | grep -v ':'); do
  az sql server firewall-rule create -g rg-techit-prod-aa -s sql-techit-prod-aa \
    -n "app-out-${ip//./-}" --start-ip-address $ip --end-ip-address $ip -o none
done

az sql server firewall-rule delete -g rg-techit-prod-aa -s sql-techit-prod-aa -n AllowAllWindowsAzureIps
az sql server firewall-rule delete -g rg-techit-prod-aa -s sql-techit-prod-aa -n ClientIp-2026-12-3_15-24-0
```

**Configuration finale du serveur SQL** :

| Élément | État |
|---------|------|
| Accès réseau public | Réseaux sélectionnés |
| Règle VNet `allow-snet-private` | ✅ Ready |
| Règles IP `app-out-*` | ✅ 31 règles |
| Exception « services Azure » | ❌ Désactivée |
| Plage `0.0.0.0 – 255.255.255.255` | ❌ Aucune |

✅ Le site lit toujours la base après restriction.

---

## Étape 7 – Supervision & clôture FinOps

### Tableau de bord `dash-techit-prod-aa` (partagé)

| Vignette | Ressource | Métrique | Valeur sur 24 h |
|----------|-----------|----------|-----------------|
| Temps de réponse | `app-techit-web-aa` | Average Response Time (Moy) | 4,66 s |
| Erreurs HTTP | `app-techit-web-aa` | Http Server Errors (Somme) | 0 |
| CPU base | `sqldb-techit-clients` | App CPU percentage (Moy) | 0,62 % |

Les pics de temps de réponse (~25 s) correspondent aux **démarrages à froid** (plan F1 + réveil de la base serverless).

### Alertes

**Groupe d'actions** `ag-techit-email-aa` (affichage `techitmail`) – e-mail vers `alexandra.assaga@git.swiss` (adresse vérifiée).

```bash
az monitor action-group create -g rg-techit-prod-aa -n ag-techit-email-aa \
  --short-name techitmail --action email alexandra alexandra.assaga@git.swiss
```

| Règle | Ressource | Condition | Fenêtre / fréquence | Gravité |
|-------|-----------|-----------|---------------------|---------|
| `alert-sql-cpu-80` (portail) | `sqldb-techit-clients` | Moyenne `cpu_percent` > 80 % | 5 min / 1 min | 2 – Avertissement |
| `alert-app-http5xx` (CLI) | `app-techit-web-aa` | Total `Http5xx` > 0 | 5 min / 1 min | 1 – Erreur |

```bash
APPID=$(az webapp show -g rg-techit-prod-aa -n app-techit-web-aa --query id -o tsv)

az monitor metrics alert create -g rg-techit-prod-aa -n alert-app-http5xx \
  --scopes $APPID --condition "total Http5xx > 0" \
  --window-size 5m --evaluation-frequency 1m --severity 1 \
  --action ag-techit-email-aa \
  --description "Erreurs HTTP 5xx detectees sur app-techit-web-aa"
```

> Le bouton **Tester** du groupe d'actions a renvoyé une erreur temporaire côté Azure (état « Inconnu ») : test à renouveler.

### Clôture FinOps

- Arrêt automatique des VMs chaque soir à 23:00 (désallocation).
- Arrêt manuel en dehors des heures de travail : `az vm deallocate -g rg-techit-prod-aa -n <vm>`.
- **Après validation du TP** : `az group delete -n rg-techit-prod-aa --yes` pour stopper toute facturation.

---

## Écarts par rapport à l'énoncé

| Énoncé | Réalisé | Justification |
|--------|---------|---------------|
| Taille `Standard_B1s` | `Standard_B2ats_v2` | B1s indisponible dans l'abonnement et marquée « mise hors service » ; B2ats_v2 = équivalent économique (~7 $/mois) |
| Jumpbox dans `snet-public` | Azure Bastion **Developer** | Quota régional de 4 vCPU atteint ; Bastion Developer est gratuit et plus sûr (aucune IP publique) |
| URL `app-techit-web-aa.azurewebsites.net` | URL avec suffixe unique | « Nom d'hôte par défaut unique » imposé par Azure sur les nouvelles applications |
| Import `.bacpac` | Base d'exemple AdventureWorksLT | Option prévue par l'énoncé, sans compte de stockage |
| SSH depuis `snet-public` | Règle 110 + règle 100 pour Bastion | Règle conservée pour une future Jumpbox |

---

## Retour d'expérience

| Difficulté | Cause | Solution |
|------------|-------|----------|
| Erreur *« role assignment already exists »* (Centre de déploiement) | Identité OIDC créée lors d'une 1re tentative | Resélection de l'identité **existante** puis un seul enregistrement |
| Erreur SQL **40613** puis **502** | Réveil de la base serverless après auto-pause | Actualisation après ~1 min ; `login_timeout=60` dans le code |
| `QuotaExceeded` à la création de la Jumpbox | Limite de 4 vCPU par région | Azure Bastion Developer |
| Test port 1433 en échec depuis les VMs | `snet-private` sans sortie Internet + pare-feu SQL | Service Endpoint `Microsoft.Sql` + règle VNet |
| Session Bastion figée | Association du NSG au sous-réseau | Reconnexion Bastion |
| Validation de l'alerte bloquée (onglet Actions) | Groupe d'actions déjà créé en CLI | Sélection du groupe existant |
| Upload GitHub : seuls 2 fichiers envoyés | `Ctrl + A` dans la fenêtre d'upload ne prend pas les dossiers | Glisser-déposer des dossiers depuis l'Explorateur, ou édition directe du fichier (crayon ✏️) |
| Fichier non mis à jour malgré un déploiement réussi | Fichier envoyé dans le mauvais dossier ou upload ignoré | Vérifier la date du fichier dans le dépôt (`templates/`, `static/`) puis l'éditer directement |
| Photos produits non affichées | Lien de la **page** (Pinterest, Pexels) au lieu du lien de l'**image** | Clic droit → *Copier l'adresse de l'image* (`i.pinimg.com`, `images.pexels.com`) |
| `Incorrect syntax near '/'` dans l'Éditeur de requête | Caractères invisibles collés (espaces spéciaux, apostrophe typographique) | Requête recollée proprement, apostrophes retapées au clavier |
| `Failed to fetch` / erreur 40613 dans l'Éditeur de requête | Session expirée ou base serverless en pause | Se déconnecter / reconnecter, attendre ~1 min puis relancer |

**Amélioration possible (hors budget)** : App Service en plan Basic+ avec intégration VNet et point de terminaison privé SQL dans `snet-private`, pour supprimer totalement l'accès public à la base.

---

## Structure du dépôt

```
techit-web/
├── .github/workflows/main_app-techit-web-aa.yml   # CI/CD GitHub Actions (généré par Azure)
├── app.py                                        # Application Flask : routes, accès Azure SQL, création du schéma, sécurité
├── requirements.txt                              # flask, pymssql, gunicorn
├── templates/                                    # Pages HTML (Jinja2)
│   ├── base.html                                 # Gabarit commun (menu, panier, messages, pied de page)
│   ├── index.html                                # Accueil : produits vedettes + widget Pinterest
│   ├── carte.html                                # Catalogue par catégorie
│   ├── _produit.html                             # Carte produit réutilisable (photo, prix, ajout au panier)
│   ├── a_propos.html                             # Présentation de la boutique
│   ├── contact.html                              # Formulaire de contact
│   ├── panier.html                               # Panier, date de retrait, message, validation
│   ├── inscription.html / connexion.html         # Comptes clients
│   ├── mes_commandes.html                        # Historique et statut des commandes
│   ├── admin.html                                # Administration : commandes et statuts
│   └── admin_messages.html                       # Administration : messages reçus
├── static/
│   ├── style.css                                 # Feuille de style
│   ├── images/                                   # (optionnel) photos locales
│   └── videos/                                   # (optionnel) vidéo de fond accueil.mp4
├── sql/schema.sql                                # Schéma « patisserie » et requêtes utiles (documentation)
└── README.md                                     # Ce document
```
