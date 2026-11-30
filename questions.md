# Design

- "The composition allocates the Output and passes it to the constructor" what does this mean?
- we decided that collect_inputs lives in the base Component. why? is it to handle TimeStepPair/Pair "only"?
- "level" for time and TimeStepPair may be replaced by a more desriptive term? step? that's the term usually used for time-stepping schemes. predictor step, corrector step, multi-step methods. does it introduce ambiguity if we use it here?
- what if a new component needs to declare a recipe of its own that doesn't exist in icon4py yet? can that be local to the component?
- I forgot if we bikeshed this already: `after_apply`, isn't `after_increments` better? apply is a legacy of apply tendencies / increments? and so is resolution.apply -> resolution.increment? or alternatively the two resolution methods are merged into one `apply_increments` which first applies linear_increments and then the other applies.... after_linear_increments ? I'm not sure what's the solution, but apply doesn't sound like the best we can do...

# MWE
- I added some comments to the sources, please commit those
- I'm getting all these errors/warnings:
```
class ExnerThetaFromTemperature(fw.Component["ExnerThetaFromTemperature.Input", fw.Empty]):     ● Class definition for "ExnerThetaFromTemperature" depends on itself
```
why and should we do something about it?
- we still have PrognosticState in model_proposed, but a large reason for the present work was to reduce/eliminate the hard boundary between the current Prognostic/Diagnostic states. the reason they are still isolated (and isolated from e.g. TracerState) is the Pair/TimeStepPair levels and the swaps and that's it? or is there more?
- I forgot: we should change `of` in Quantity to `tendency_of`. `of` alone isn't clear
- 
