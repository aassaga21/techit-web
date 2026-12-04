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
7. [Étape 5 – Réseau interne (VMs)](#étape-5--réseau-interne-vms)
8. [Étape 6 – Sécurisation (NSG & pare-feu SQL)](#étape-6--sécurisation-nsg--pare-feu-sql)
9. [Étape 7 – Supervision & clôture FinOps](#étape-7--supervision--clôture-finops)
10. [Écarts par rapport à l'énoncé](#écarts-par-rapport-à-lénoncé)
11. [Retour d'expérience](#retour-dexpérience)
12. [Structure du dépôt](#structure-du-dépôt)

---

## Architecture

```mermaid
flowchart LR
    user([Utilisateur Internet]) -- HTTPS --> app

    subgraph rg[rg-techit-prod-aa · Sweden Central]
        app[App Service F1<br/>app-techit-web-aa<br/>Python 3.12 / Flask]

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
| Web App | `app-techit-web-aa` | Python 3.12 | **0 $** |
| VMs | `vm-techit-int01`, `vm-techit-int02` | Standard_B2ats_v2, SSD Standard | ~7 $/mois chacune (24h/24) |
| Accès admin | Azure Bastion **Developer** | Partagé | **Gratuit** |
| Groupe d'actions | `ag-techit-email-aa` | E-mail | Gratuit |
| Règles d'alerte | `alert-sql-cpu-80`, `alert-app-http5xx` | Métriques | ~0,10 $/mois chacune |
| Tableau de bord | `dash-techit-prod-aa` | Partagé | Gratuit |

---

## Étape 1 – Gouvernance & FinOps

- Groupe de ressources **`rg-techit-prod-aa`** en **Sweden Central**.
- Étiquettes : `Environnement: Production`, `Client: TechIT`, `Proprietaire: Alexandra Assaga`.

### Alerte de budget (Cost Management)

Budget existant `budget_mensuel_50_euro_cours_azure` (50 USD/mois – la devise du compte de facturation est l'USD), complété par une alerte précoce :

| Type | % du budget | Montant | Rôle |
|------|-------------|---------|------|
| Coût réel | **20 %** | **10 $US** | Alerte précoce (≈ 10 € demandés par l'énoncé) |
| Coût réel | 80 % | 40 $US | Proche de la limite |
| Coût prévu | 100 % | 50 $US | Prévision de dépassement |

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

**Vérification** (Éditeur de requête) :

```sql
SELECT TOP 10 CustomerID, FirstName, LastName, CompanyName, EmailAddress
FROM SalesLT.Customer;
```

✅ 10 lignes retournées.

---

## Étape 4 – Application web (App Service)

### Création

| Paramètre | Valeur |
|-----------|--------|
| Web App | `app-techit-web-aa` – Code – **Python 3.12** – Linux – Sweden Central |
| Plan | **Gratuit F1** |
| Application Insights / Defender | Non (facturés) |
| Authentification de base | Désactivée |

> ⚠️ **Nom d'hôte par défaut unique** : Azure active désormais d'office cette option. L'URL est donc `app-techit-web-aa-bth8h4dta0b8arb3.swedencentral-01.azurewebsites.net` et non `app-techit-web-aa.azurewebsites.net`.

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

✅ Page *« Connexion à sqldb-techit-clients réussie – 10 clients affichés »* en HTTPS.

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

✅ Le site affiche toujours les 10 clients après restriction.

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

**Amélioration possible (hors budget)** : App Service en plan Basic+ avec intégration VNet et point de terminaison privé SQL dans `snet-private`, pour supprimer totalement l'accès public à la base.

---

## Structure du dépôt

```
techit-web/
├── .github/workflows/main_app-techit-web-aa.yml   # CI/CD GitHub Actions (généré par Azure)
├── app.py                                        # Application Flask : page vitrine + lecture SQL
├── requirements.txt                              # flask, pymssql, gunicorn
└── README.md                                     # Ce document
```
