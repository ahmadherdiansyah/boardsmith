# Judging checklist by category

Use the circuit's real conditions (from nets and datasheets). Each item says what to check and why it matters.

## Capacitors (MLCC)
- **Dielectric.** C0G/NP0 for RF, filters, oscillator load, timing: stable with voltage and temperature. X7R/X5R for
  decoupling and bulk. Y5V/Z5U: avoid (lose most capacitance). A coupling cap (DC block, AF coupling) can be X7R.
- **DC bias.** X5R/X7R lose capacitance under DC: a 10 µF 6.3 V 0603 at 5 V may give 3 µF. Rate at ≥ 2× the rail
  for bulk caps or pick a larger case/higher voltage; check the vendor's DC-bias curve if the value matters.
- **Voltage.** ≥ 1.5–2× the working voltage; more on inputs that see hot-plug spikes (USB, battery).
- **Value/package consolidation.** 100 nF, 1 µF, 10 µF, 22 pF, 1 nF, 10 nF exist as JLC basic parts in 0402/0603/0805.

## Resistors
- Power: P = V²/R or I²R with ≥ 2× margin; voltage rating for high-voltage dividers.
- 1 % thick film is the default; thin film/0.1 % only where accuracy matters (references, current sense).
- Current sense: low-ohm, power rating, Kelvin layout.

## Inductors
- **Power:** Isat above peak current (ripple included) with margin, Irms for heating, DCR for efficiency.
- **RF:** Q at the operating frequency and self-resonant frequency well above it (SRF ≥ 2–3× f). Wire-wound (e.g.
  Murata LQW) for high Q; multilayer is cheaper but lossy. Tolerance ±2–5 % for filters.

## RF parts
- Frequency range covers the band with margin; insertion loss, isolation, P1dB/IIP3 vs the signal levels.
- Absolute maximum RF input power (PA inputs, LNAs, switches) vs worst-case drive.
- Filters: check the passband actually lands on the band (compute f = 1/(2π√LC) for LC sections).

## Regulators and power ICs
- VIN max (abs max and recommended) vs the real input including spikes; dropout at minimum input.
- Output current with margin; thermal: P = (VIN − VOUT) × I for LDOs, θJA of the package.
- EN pin: must not float unless the datasheet says it has a pull-down.
- Required input/output capacitance and ESR range.

## Oscillators, crystals, TCXOs
- Frequency, stability (ppm) vs what the radio/protocol needs, supply range, output type (clipped sine, CMOS),
  load capacitance for crystals (C_L = (C1·C2)/(C1+C2) + C_stray).
- Pinout differs between vendors of the same package: verify pin 1/3 (output, VCC, GND, VC).

## Connectors and mechanical
- Mating part exists and is buyable; pitch, height, current rating per pin.
- Hand assembly: through-hole or ≥ 0603 passives, avoid QFN with < 0.5 mm pitch unless the user reflows.

## ICs in general
- Lifecycle (not EOL/NRND), second source if the part is critical, package the user can assemble.
- Abs max on every pin that touches another domain (5 V-tolerant I/O, strapping pins, open-drain vs push-pull).
- Overkill check: a big MCU or exotic part where a common one does the job raises cost and availability risk.

## Availability heuristics
- Stock below ~20× the build, or a single distributor holding it: plan a second choice.
- `stop_product` on LCSC: replace now, even if some stock remains.
- Prefer JLC basic parts for passives; accept extended parts where the function needs them, but count them.

## Known traps (seen in real reviews)
- **LCSC/jlcsearch parametric text can show the family range, not the part's.** KDS 1XXD26000MAA and 1XTW26000MAA
  are listed as "1.7V~3.6V", but their datasheets give 1.8/2.2/2.8 V variants and 1.7-1.9 V. 2T026000VY is listed
  "±500ppb" while its datasheet says ±1.5 ppm over temperature. Supply range and stability come from the datasheet only.
- **Some LCSC "datasheet" links are not datasheets.** Samsung MLCC codes (CL10C471JB8NNNC, CL21B105KBFNNNE) point to a
  generic RoHS declaration; datasheet-db marks it `compliance`. Specs then come from the maker's product page.
- **3.3 V rails vs "3.3 V max" parts.** A ±1-2 % LDO puts 3.33-3.37 V on a part whose recommended max is 3.3 V
  (PE4259). Usually inside abs max, but say so.
- **TCXO pin 1** is VC/AFC on some families and NC/GND on others: grounding a VC pin pulls the frequency.
