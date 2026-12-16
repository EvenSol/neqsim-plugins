import neqsim.thermo.system.SystemSrkEos;
import neqsim.thermodynamicoperations.ThermodynamicOperations;

/** Direct SRK reference for the five-component gas in benchmarks/flow.py. */
class EnvelopeReference {
  public static void main(String[] args) throws Exception {
    // Keep the solver's component order fixed for a pointwise comparison of the
    // continuation steps. Use the public API without MCP or PhaseEnvelopeRunner.
    SystemSrkEos gas = new SystemSrkEos(288.15, 1.01325);
    gas.addComponent("ethane", 0.08);
    gas.addComponent("n-heptane", 0.01);
    gas.addComponent("propane", 0.04);
    gas.addComponent("methane", 0.85);
    gas.addComponent("n-butane", 0.02);
    gas.setMixingRule("CLASSIC");
    ThermodynamicOperations ops = new ThermodynamicOperations(gas);
    ops.calcPTphaseEnvelope();
    for (String branch : new String[] {"dew", "bubble"}) {
      String prefix = branch.equals("bubble") ? "bub" : "dew";
      double[] temperatures = ops.get(prefix + "T");
      double[] pressures = ops.get(prefix + "P");
      if (temperatures.length != pressures.length) {
        throw new IllegalStateException("Incomplete " + branch + " branch");
      }
      for (int i = 0; i < temperatures.length; i++) {
        // Named arrays use NaN separators between segments.
        if (Double.isNaN(temperatures[i]) && Double.isNaN(pressures[i])) {
          continue;
        }
        emit(branch, temperatures[i], pressures[i]);
      }
    }
    for (String key : new String[] {"criticalPoint1", "cricondenbar", "cricondentherm"}) {
      double[] pair = ops.get(key);
      emit(key, pair[0], pair[1]);
    }
  }

  private static void emit(String key, double kelvin, double bara) {
    if (!Double.isFinite(kelvin) || !Double.isFinite(bara) || kelvin <= 0 || bara <= 0) {
      throw new IllegalStateException("Invalid " + key + " state");
    }
    System.out.println("PT " + key + " " + kelvin + " " + bara);
  }
}
