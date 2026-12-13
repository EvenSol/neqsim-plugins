import neqsim.thermo.system.SystemSrkCPAstatoil;
import neqsim.thermodynamicoperations.ThermodynamicOperations;

/** Direct reference for the public 90/10 methane and water TP flashes. */
class FlashReference {
  public static void main(String[] args) {
    if (args.length == 0) {
      flash(293.15, 40.0, false);
      return;
    }
    if (args.length % 2 != 0) {
      throw new IllegalArgumentException("Expected pairs of temperature in K and pressure in bara");
    }
    for (int i = 0; i < args.length; i += 2) {
      flash(Double.parseDouble(args[i]), Double.parseDouble(args[i + 1]), true);
    }
  }

  private static void flash(double temperature, double pressure, boolean batch) {
    var system = new SystemSrkCPAstatoil(temperature, pressure);
    system.addComponent("methane", 0.9);
    system.addComponent("water", 0.1);
    system.setMixingRule(10);
    system.setMultiPhaseCheck(true);
    new ThermodynamicOperations(system).TPflash();
    system.init(1);
    if (system.getNumberOfPhases() != 2) {
      throw new IllegalStateException("Expected two phases in the public methane-water case");
    }
    for (int i = 0; i < system.getNumberOfPhases(); i++) {
      var phase = system.getPhase(i);
      var methane = phase.getComponent("methane");
      var water = phase.getComponent("water");
      var values = String.join("\t", phase.getPhaseTypeName(), Double.toString(phase.getBeta()),
          Double.toString(methane.getx()), Double.toString(water.getx()));
      if (batch) {
        System.out.println(String.join("\t", "STATE", Double.toString(system.getTemperature()),
            Double.toString(system.getPressure()), values,
            Double.toString(methane.getFugacityCoefficient()),
            Double.toString(water.getFugacityCoefficient())));
      } else {
        System.out.println("PHASE\t" + values);
      }
    }
  }
}
