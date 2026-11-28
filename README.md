# Device Understudy

Learn the observable behavior of a shared acquisition instrument, then test its client while the bench is offline.

| Location | Purpose |
| --- | --- |
| host/ | Python standard-library device ABI, active learner, table interpreter, oracle and CLI |
| guest/ | QNX 8 C sources for two resource managers, acquisition client and bench tools |
| scripts/ | Reproduction and target spike helpers |
| tests/ | Windows-compatible unit and experiment tests |
| docs/ | Protocol, target checks and evidence interpretation |

Original work under the MIT license. The reference instruments are simulated. The host tools run locally. QNX build and runtime verification require an authorized SDK and guest.
