# Requirements and architecture

Mistakes here survive ERC and DRC, because both only compare the board with the
schematic you drew.

## Requirements

Take what the request already says and propose a default for the rest. Ask only
what changes the design, together, in one message. These usually do:

- **Power:** source, voltage range, available current, battery and charging.
- **Size and mounting:** outline, height, holes, which edge each connector is on.
- **Use:** temperature, enclosure, water, who plugs what in.
- **Making it:** quantity, budget, fab, who assembles, smallest part to hand solder.
- **Radio or mains:** a certified module or your own RF; any mains voltage needs
  the user's explicit decision and a qualified review.

## Block diagram

One block per function. Label each connection with its interface, voltage and
direction. Look for level mismatches, two things driving one line, and signals
that stay powered while the part they enter is off.

## Power budget

1. Add a `[[rail]]` for each voltage and a `[[load]]` for each consumer.
2. Use the **peak** current, with the datasheet page as `source`. Radio transmit,
   motors, displays and LEDs are the usual surprises.
3. A regulator's `limit_ma` is what it can supply at this input voltage and
   temperature, which may be below the headline number.
4. Run `pcbflow.py power DIR`. It sums each rail back to the source: an LDO draws
   what it delivers, a buck or boost is worked out from power and efficiency.
5. Exit 1 means over a limit or out of dropout headroom: change the design.
   Report every UNVERIFIED line at the gate.
6. Take the loss column to thermal-design for any regulator that may get warm.

The script leaves out quiescent current, input tolerance and cable drop. For a
battery or long-cable design, repeat it with the lowest input voltage.

A USB-C sink needs its own 5.1 kΩ pull-down on each of CC1 and CC2. How much
current it may take depends on what the source advertises.

## Pin map

Add a `[[pin]]` for each used pin of the MCU and other multi-function parts. For
each one check the datasheet for:

- strapping or boot-mode function, and its level at reset with the circuit attached;
- input-only, or already used by flash, USB or the debugger;
- whether the peripheral can reach that pin, and ADC limits while the radio runs;
- voltage tolerance.

Keep programming, reset and boot access, plus a serial or debug port. Choose
between equivalent pins later by which gives fewer crossings on the board.
