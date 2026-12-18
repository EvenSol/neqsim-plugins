# Characterize one laboratory bottle

Record the actual NeqSim version and source table. Resolve the bottle,
reservoir temperature, stock conditions, mole basis, measured cut properties
and assumed data. Keep the laboratory composition unchanged. Do not send
a report to an external service without authorization.

If available, characterizeFluid takes reportJson with eos, temperatureC,
componentsMolPct, optional tbp, plus and groups. Use gMol and densityGcm3
for each heavy cut. First omit fit. If tuning was requested, pass lab.pbBara
and lab.gor with fit.minGmol, maxGmol, minKij and maxKij. Preserve before
and after residuals. Report the fitted effective molar mass separately.

For a local Java fallback select PedersenPR before adding PR cuts. Use
addTBPfraction and addPlusFraction with kg/mol and g/cm³. NeqSim 3.32.0
accepts a plus cut named C10+ or C7+. Earlier releases need C10. Configure groups on
getCharacterization().configureLumping().model("PVTlumpingModel").plusFractionGroups(n).build()
before characterisePlusFraction(). Apply the required mixing rule and
volume correction. Clone the same feed for bubble pressure and the stock
flash. Do not substitute a differential liberation GOR.

Compare Bo, densities, gas gravity and grouped liquid and vapour analyses
against observations excluded from the fit. Identify this as single-bottle
evidence. Export EclipseFluidReadWrite.toE300String(fluid, reservoirTempC)
and reimport locally. Check RTEMP, group order, BIC, composition, pressure
and GOR against declared tolerances. Report unresolved differences and
deliver the deck alongside the replayable input and a residual table.
