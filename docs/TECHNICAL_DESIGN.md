# Dossier Technique de Conception — Simulateur Web Cycle de Rankine à l'Ammoniac

## 1. Sources de Référence Analysées

1. **`Abstract_2.pdf`** : *Rankine Power Plant Cycle Utilizing Ammonia with Surface and Deep-Water Heat Exchange*, Bellisima D. Chatumba & Emmanuel Mtatiro, Marwadi University, Rajkot, Gujarat (projet FOSSEE DWSIM).
2. **`COMPLETE_FLOWSHEET.dwxmz`** : Simulation DWSIM version **8.6.6.0** (enregistrée le 07/02/2024), extraite et analysée via son fichier XML principal (`7a0fa02e-8318-4e22-a356-911e6c470540.xml`).

---

## 2. Modèle Thermodynamique de Référence (DWSIM)

- **Package thermodynamique** : `PengRobinsonPropertyPackage` — Équation d'état cubique de **Peng-Robinson (PR)**.
- **Composants déclarés** :
  - **Ammonia (`NH3`)** — CAS `7664-41-7`, $M = 17.03052\text{ g/mol}$, $T_c = 405.4\text{ K}$, $P_c = 11\,353\,000\text{ Pa}$, $\omega = 0.256$.
  - **Water (`H2O`)** — CAS `7732-18-5`, $M = 18.01528\text{ g/mol}$, $T_c = 647.14\text{ K}$, $P_c = 22\,064\,000\text{ Pa}$, $\omega = 0.344$.
- **Paramètre d'interaction binaire** présent dans le XML DWSIM : $k_{ij}(\text{Water}, \text{Ammonia}) = -0.2533$.
- **Algorithme de flash DWSIM** : `NestedLoops`, tolérances $10^{-4}$, 100 itérations max.
- **Options DWSIM notables** : `LiquidDensityCalculationMode_Subcritical = Rackett_and_ExpData`, `LiquidDensity_UsePenelouxVolumeTranslation = true`, `EnthalpyEntropyCpCvCalculationMode = LeeKesler` (pour gaz idéal + résidu PR).

---

## 3. Topologie Exacte du Flowsheet Reconstitué

Le procédé comprend **3 circuits indépendants** (aucun mélange entre fluide de travail et fluides d'échange) et **16 objets de simulation** :

### 3.1 Boucle Ammoniac (Fluide de travail)
```
Courant 1 ──► [Turbine X-1] ──► Courant 2 ──► [Condenseur HX-3 (côté chaud)] ──► Courant 3
                  │                                                                    │
                  ▼ (E1 = 32.210 kW)                                                   ▼
                                                                              [Pompe PUMP-1] ◄── (E4 = 0.517 kW)
                                                                                       │
                                                                                       ▼
Courant 1 ◄── [Recycle R-1] ◄── Courant 1A ◄── [Évaporateur HX-2 (côté froid)] ◄── Courant 4
```

### 3.2 Circuits Auxiliaires d'Eau (Échanges indirects)
- **Eau profonde (source froide dans HX-3)** :
  `DEPTH WATER IN` ──► `[HX-3 côté froid]` ──► `DEPTH WATER OUT`
- **Eau de surface (source chaude dans HX-2)** :
  `SURFACE WATER IN` ──► `[HX-2 côté chaud]` ──► `SURFACE WATER OUT`

---

## 4. Paramètres Opératoires Extraits du Fichier DWXMZ

### 4.1 Courants d'entrée spécifiés
| Courant | Spécification DWSIM | $T$ (°C) | $P$ (Pa / atm) | Débit massique | Composition molaire |
|---|---|---|---|---|---|
| `1` (Ammoniac) | `Temperature_and_VaporFraction` ($T=20\,^\circ\text{C}$, $VF=1.0$) | 20.0 | Calculée : $854\,616.59\text{ Pa}$ ($8.43441\text{ atm}$) | $1.0\text{ kg/s}$ ($1000\text{ g/s}$) | 100 % $\text{NH}_3$ |
| `SURFACE WATER IN` | `Temperature_and_Pressure` | 25.0 | $101\,325\text{ Pa}$ ($1.0\text{ atm}$) | $180.7714591\text{ kg/s}$ | 100 % $\text{H}_2\text{O}$ |
| `DEPTH WATER IN` | `Temperature_and_Pressure` | 5.0 | $101\,325\text{ Pa}$ ($1.0\text{ atm}$) | $35.35637892\text{ kg/s}$ | **Anomalie DWSIM** : 50 % $\text{NH}_3$ / 50 % $\text{H}_2\text{O}$ (voir § 5) |

### 4.2 Équipements
| Tag | Type DWSIM | Mode de calcul | Paramètres exacts extraits | Résultats DWSIM |
|---|---|---|---|---|
| `X-1` | `Expander` (Turbine) | `OutletPressure`, `Adiabatic` | $P_{\text{out}} = 613\,144.93\text{ Pa}$ ($6.05127\text{ atm}$), $\eta_{\text{ad}} = 75\,\%$ | $W_t = 32.2100\text{ kW}$, $T_{\text{out}} = 10.000\,^\circ\text{C}$, $VF_2 = 0.98468$ |
| `HX-3` | `HeatExchanger` | `OutletVaporFraction1`, `CounterCurrent` | $VF_{1,\text{out}} = 0.0$, $\Delta P_1 = \Delta P_2 = 0\text{ Pa}$, $F_{\text{LMTD}} = 1$, pertes = 0 | $Q = 1243.8328\text{ kW}$, $T_{3} = 10.000\,^\circ\text{C}$, $T_{\text{dw,out}} = 7.04328\,^\circ\text{C}$ |
| `PUMP-1` | `Pump` | `OutletPressure`, `IgnorePhase=true` | $P_{\text{out}} = 854\,616.59\text{ Pa}$ ($8.43441\text{ atm}$), $\eta_p = 75\,\%$ | $W_p = 0.5168\text{ kW}$, $T_4 = 10.0770\,^\circ\text{C}$ |
| `HX-2` | `HeatExchanger` | `OutletVaporFraction1`, `CounterCurrent` | $VF_{1,\text{out}} = 1.0$, $\Delta P_1 = \Delta P_2 = 0\text{ Pa}$, $F_{\text{LMTD}} = 1$, pertes = 0 | $Q = 1275.5260\text{ kW}$, $T_{1A} = 20.000\,^\circ\text{C}$, $T_{\text{sw,out}} = 23.4342\,^\circ\text{C}$ |
| `R-1` | `Recycle` | Substitution directe (`None`) | Max iter = 50, tol. $T=0.1\text{ K}$, $P=10132.5\text{ Pa}$, $\dot{m}=0.01\text{ kg/s}$, $VF=0.01$, $h=1\text{ kJ/kg}$ | Convergé en 1 itération |

---

## 5. Anomalies Scientifiques Identifiées dans les Documents de Référence

1. **Contamination de `DEPTH WATER IN` dans `COMPLETE_FLOWSHEET.dwxmz` (50 % NH3 / 50 % H2O)** :
   - Dans le fichier `.dwxmz`, le courant `DEPTH WATER IN` a été laissé à une composition équimolaire `Ammonia = 0.50`, `Water = 0.50` (fractions massiques : $48.60\,\%\text{ NH}_3$, $51.40\,\%\text{ H}_2\text{O}$).
   - Conséquence observable dans `Abstract_2.pdf` (Tableau 2) : à $5\,^\circ\text{C}$ et $1\text{ atm}$, l'« eau profonde » présente une fraction vapeur de $0.1724$ à l'entrée et $0.1901$ à la sortie ($7.04328\,^\circ\text{C}$). De l'eau pure à $5\,^\circ\text{C}$ et $1\text{ atm}$ est strictement **liquide sous-refroidie ($VF = 0$)**.
   - **Conséquence physique avec eau pure ($\text{H}_2\text{O} = 100\,\%$) au débit de $35.3564\text{ kg/s}$** : pour rejeter $Q_{\text{HX-3}} \approx 1244\text{ kW}$ avec de l'eau liquide pure ($c_p \approx 4.20\text{ kJ/(kg}\cdot\text{K)}$), l'échauffement de l'eau vaut $\Delta T \approx \frac{1244}{35.3564 \times 4.20} \approx 8.38\text{ K}$, soit $T_{\text{out}} \approx 13.38\,^\circ\text{C} > 10.0\,^\circ\text{C}$ (température de condensation du $\text{NH}_3$). Cela crée un **croisement thermique (pinch négatif)** dans `HX-3`.
   - **Politique du simulateur** :
     - Le simulateur modélise l'eau profonde et l'eau de surface comme des circuits d'**eau pure ($100\,\%\text{ H}_2\text{O}$)** par défaut, conformément aux lois physiques.
     - Le rapport de validation conserve les valeurs du PDF/DWSIM et signale explicitement cette anomalie de composition et le croisement thermique associé lorsque le débit PDF ($35.3564\text{ kg/s}$) est utilisé avec de l'eau pure.
     - Un second scénario pré-configuré (*Eau pure optimisée sans croisement*) augmente le débit d'eau profonde (p. ex. $85\text{ kg/s}$) pour satisfaire le pincement $\Delta T_{\min} > 0$.

2. **Bilan global de cycle dans DWSIM** :
   - $W_{\text{net}} = W_t - W_p = 32.2100 - 0.5168 = 31.6932\text{ kW}$
   - $\eta_{\text{cycle}} = \frac{W_{\text{net}}}{Q_{\text{HX-2}}} = \frac{31.6932}{1275.5260} = 2.485\,\%$
   - Fermeture du bilan énergétique sur l'ammoniac : $Q_{\text{HX-2}} + W_p - W_t - Q_{\text{HX-3}} = 1275.5260 + 0.5168 - 32.2100 - 1243.8328 = 0.0000\text{ kW}$.

3. **Hypothèses explicites en cas de données manquantes** :
   - **Coefficients de transfert global $U$ et surfaces $A$** : dans `COMPLETE_FLOWSHEET.dwxmz`, `Area = 1 m²` est une valeur factice générée par DWSIM en mode `OutletVaporFraction1`, produisant des $U$ irréalistes ($149\,973\text{ W/(m}^2\cdot\text{K)}$ et $319\,811\text{ W/(m}^2\cdot\text{K)}$). En mode dimensionnement (`Design_UA`), nous supposons par défaut un coefficient typique $U = 1500\text{ W/(m}^2\cdot\text{K)}$ (clairement identifié comme hypothèse) ou calculons $U\cdot A = Q / (F\cdot\Delta T_{\text{lm}})$.
   - **Pincement minimal acceptable** : hypothèse par défaut $\Delta T_{\min} = 1.0\text{ K}$ (configurable).
   - **Marge de pression nette positive à l'aspiration (NPSH)** et absence de pertes thermiques dans les échangeurs ($Q_{\text{loss}} = 0$) : conformément au XML DWSIM.
