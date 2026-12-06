import neqsim.thermo.system.SystemSrkCPAstatoil;
import neqsim.thermodynamicoperations.ThermodynamicOperations;

/** Direct Java reference for the session package's Python/JPype example. */
class FlashReference {
  public static void main(String[] args) {
    var system = new SystemSrkCPAstatoil(293.15, 40.0);
    system.addComponent("methane", 0.9);
    system.addComponent("water", 0.1);
    system.setMixingRule(10);
    system.setMultiPhaseCheck(true);
    new ThermodynamicOperations(system).TPflash();
    system.init(1);
    for (int i = 0; i < system.getNumberOfPhases(); i++) {
      var phase = system.getPhase(i);
      System.out.println(String.join("\t", "PHASE", phase.getPhaseTypeName(),
          Double.toString(phase.getBeta()), Double.toString(phase.getComponent("methane").getx()),
          Double.toString(phase.getComponent("water").getx())));
    }
  }
}
