import neqsim.thermo.system.SystemSrkCPAstatoil;
import neqsim.thermodynamicoperations.ThermodynamicOperations;

/** Case 03 direct API check, independent of the MCP mapper and JSON bindings. */
class HydrateReference {
  public static void main(String[] args) throws Exception {
    double[] pressures = {75.0, 60.0, 45.0};
    double[] temperatures = {10.0, 8.0, 7.0};
    for (double meg : new double[] {0.0, 0.01}) {
      for (int i = 0; i < pressures.length; i++) {
        // Fixed methane/water ratio of 9:1. MEG is on a total feed mole basis.
        SystemSrkCPAstatoil fluid = new SystemSrkCPAstatoil(temperatures[i] + 273.15, pressures[i]);
        fluid.addComponent("methane", meg == 0 ? 0.9 : 0.891);
        fluid.addComponent("water", meg == 0 ? 0.1 : 0.099);
        if (meg > 0) {
          fluid.addComponent("MEG", meg);
        }
        // Same CPA default as NeqSim 3.32.0 FluidDefaults.defaultMixingRule.
        fluid.setMixingRule("CLASSIC_TX_CPA");
        fluid.setMultiPhaseCheck(true);
        fluid.setHydrateCheck(true);
        new ThermodynamicOperations(fluid).hydrateFormationTemperature();
        double boundary = fluid.getTemperature("C");
        if (!Double.isFinite(boundary)) {
          throw new IllegalStateException("Nonfinite hydrate temperature");
        }
        System.out.println("HYDRATE " + meg + " " + pressures[i] + " " + boundary);
      }
    }
  }
}
