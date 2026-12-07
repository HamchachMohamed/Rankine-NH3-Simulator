# Simulateur Web de Cycle de Rankine à l'Ammoniac (Inspiré de DWSIM)

Application web interactive de simulation thermodynamique d'un **cycle de Rankine à l'ammoniac ($\text{NH}_3$)** exploitant l'écart thermique entre l'eau de surface et l'eau profonde ($\text{H}_2\text{O}$), basée sur le document de référence `Abstract_2.pdf` et le fichier `COMPLETE_FLOWSHEET.dwxmz` (DWSIM 8.6.6.0).

---

## Architecture Technique

### Backend (`/backend`)
Moteur de calcul scientifique indépendant en **Python 3.12 + FastAPI** :
- `thermodynamics/` : Équation d'état cubique **Peng-Robinson** via **ThermoPack 2.2.3** (translation volumique de Peneloux, paramètre d'interaction binaire $k_{ij}(\text{NH}_3, \text{H}_2\text{O}) = -0.2533$) + gestion cohérente des unités via **Pint** (`Pa`, `kPa`, `bar`, `atm`, `K`, `°C`, `J/kg`, `kJ/kg`, `kg/s`).
- `streams/` : Modèles `MaterialStream` (spécifications `TP`, `TV`, `PV`, `PH`, `PS`, `CALCULATED`) et `EnergyStream`.
- `equipment/` : Modèles mathématiques extensibles (registre `@register_equipment`) :
  - `Turbine` : détente adiabatique avec rendement isentropique ($\eta_t$).
  - `Pump` : compression liquide isentropique/réelle ($\eta_p$) et calcul de hauteur manométrique.
  - `HeatExchanger` : échangeur à deux circuits indépendants (contre-courant / co-courant, modes `OutletVaporFraction1/2`, `OutletTemp1/2`, `HeatDuty`, `Design_UA` avec résolution $Q = U A F \Delta T_{\text{lm}}$), discrétisation interne en 20 segments pour contrôle du pincement ($\Delta T_{\min}$) et détection de croisement thermique.
  - `RecycleBlock` : convergence itérative des boucles (Direct, Relaxation, Wegstein) avec tolérances configurables et détection de divergence.
- `flowsheet/` : Représentation JSON, vérificateur de degrés de liberté (DOF), tri topologique et 3 presets préconfigurés.
- `solver/` : Solveur séquentiel modulaire avec vérification stricte des résidus de conservation matière et énergie.
- `validation/` : Comparaison quantitative par rapport à `Abstract_2.pdf` et `COMPLETE_FLOWSHEET.dwxmz`, incluant l'analyse explicite des anomalies scientifiques des données sources.
- `database/` : Persistance **SQLite** des projets, flowsheets et scénarios comparatifs.
- `api/` : API REST **FastAPI** + exportation **CSV**, **Excel (`.xlsx`)** et **rapport PDF**.

### Frontend (`/frontend`)
Interface **React 18 + TypeScript + Vite** organisée en 4 zones inspirées de DWSIM :
1. **Zone 1 — Bibliothèque des équipements** : glisser-déposer ou clic pour ajouter Turbine, Pompe, Échangeur, Recycle, Courant matériel, Courant énergétique.
2. **Zone 2 — Flowsheet (React Flow)** : éditeur graphique interactif avec symboles SVG techniques, flèches directionnelles et affichage temps réel des propriétés sur les courants.
3. **Zone 3 — Paramètres** : inspecteur dynamique avec sélecteurs d'unités (`atm`, `bar`, `kPa`, `Pa`, `°C`, `K`).
4. **Zone 4 — Résultats et messages (5 onglets)** : Streams, Équipements, Performance globale ($W_{\text{net}}, \eta_{\text{cycle}}$, résidus), Graphiques **Plotly** réels ($T$-$s$, $P$-$h$, profils échangeurs, scénarios), Validation DWSIM/PDF.

---

## Démarrage Rapide

### Option 1 — Avec Docker Compose (Recommandé)
```bash
docker compose up --build
```
- Frontend accessible sur : `http://localhost:5173`
- API FastAPI (Swagger) : `http://localhost:8000/docs`

### Option 2 — Exécution Locale (Sans Docker)

#### 1. Backend
```powershell
cd backend
python -m pip install -r requirements.txt
$env:PYTHONPATH="."
uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload
```

#### 2. Frontend
```powershell
cd frontend
npm install
npm run dev
```
Ouvrir ensuite `http://localhost:5173`.

---

## Tests Scientifiques & Automatisés

```powershell
cd backend
$env:PYTHONPATH="."
python -m pytest tests/ -v
```
Couvre :
- Validation ThermoPack Peng-Robinson ($\text{NH}_3$, $\text{H}_2\text{O}$, mélanges binaires, flashs TP/PH/PS/TV/PV) et conversions Pint.
- Tests indépendants de chaque équipement (`Turbine`, `Pump`, `HeatExchanger`, `RecycleBlock`).
- Convergence du solveur complet, conservation matière/énergie, sensibilité paramétrique et détection du croisement thermique sur `HX-3`.
- Tests d'intégration API FastAPI, SQLite et exports CSV/Excel/PDF.

---

## Documentation Technique
Voir [docs/TECHNICAL_DESIGN.md](docs/TECHNICAL_DESIGN.md) pour l'analyse détaillée de `Abstract_2.pdf`, l'extraction complète de `COMPLETE_FLOWSHEET.dwxmz` et la justification de l'anomalie détectée sur `DEPTH WATER IN`.
