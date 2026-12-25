# Judging why an IC (or any key part) was chosen

Do this for every IC, module, oscillator, RF part, connector that sets the mechanics, and any part the user asks
about. Passives only need it when their value or type is unusual for the job.

## 1. State the job before looking at the part
From the schematic nets and the design notes, write what the part must do in this circuit, as numbers:
- function (e.g. "5 V → 3.3 V for an RF transceiver drawing ~45 mA, low noise")
- inputs and limits it will see (rail voltage with tolerance and spikes, current, frequency, signal level, temperature)
- interfaces (logic levels, bus, pin count the MCU can spare)
- constraints (package the user can assemble, board area, cost, buyable at LCSC/JLC, hand vs JLC assembly)
Say where each number came from (net name, design doc, datasheet of the part driving it). If unknown, say what you assumed.

## 2. Find the reason it was chosen
Look for the designer's reasoning before guessing: design docs, `design-db.json`/notes fields, schematic text,
commit messages, earlier revisions using the same part, an app note it follows. Quote it. If there is none,
write the most plausible reason and label it as inferred.

## 3. Check the part against the job, on its datasheet
Read the datasheet (see "Datasheets" in SKILL.md). For each requirement from step 1, give the datasheet value
with its page/table and the margin, e.g. "VIN abs max 6 V, recommended 5.5 V (§6.3 Recommended Operating
Conditions); rail 5.0 V ± 5 % → 0.25 V margin to recommended max: tight". Also check:
- abs max vs worst case, not typical
- required external parts (caps, ESR range, pull-ups) are in the schematic
- pin functions, polarity, strapping or EN behaviour
- lifecycle and availability (from part_audit.py)

## 4. Generate real alternatives (2–4)
Cover different kinds, not only clones:
- **Drop-in / pin-compatible** (same footprint, other vendor): lowest risk.
- **Same function, different part** (other vendor family, more common, JLC basic): e.g. LDO with higher VIN.
- **Different approach** when the job allows: a module instead of discrete RF, a buck instead of an LDO,
  an integrated switch instead of discrete PIN diodes, a different interface.
- **Remove it** if the job can be done without the part.
Find candidates with find_alt.py, the EasyEDA library search, and maker selection guides; then fetch each serious
candidate's datasheet too. A candidate without a datasheet read stays "unverified" and cannot be the recommendation.

## 5. Compare and decide
Table: rows = requirements + availability + cost + package/assembly + required changes; columns = current part
and each alternative; each cell = datasheet value with page, or stock/price with date. Then a verdict:
- **Keep** (it is the right part; say why the alternatives lose)
- **Keep, add a second source** (name it)
- **Replace** (name the part and list every schematic/footprint/firmware change it causes)
- **Redesign** (the job itself should change)

## Example (short)
U2 TLV74333P, 5V_BUS → 3V3_RF, ~50 mA.
Job: VIN 5.0 V from the Tab5 bus (tolerance unknown, assumed ±5 %), IOUT ≤ 60 mA, low noise for BK4819 + TCXO.
Datasheet (TI TLV743P, SBVS310): VIN 1.4–5.5 V recommended (§6.3, p.5), 6 V abs max (§6.1); IOUT 300 mA (§6.3); EN current 0.01 µA (Electrical Characteristics).
Finding: 5.25 V worst case is inside 5.5 V but with little margin; hot-plug spikes on the bus not known.
Alternatives: same-footprint LDOs with VIN max 6–6.5 V (check datasheet), or an LDO with 10 V+ input in SOT-23-5,
pin-compatible pinout to be confirmed. Verdict depends on the bus spike data: keep, or replace with a
higher-VIN pin-compatible LDO if one is in stock.
