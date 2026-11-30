// Modele SysML v2 d'exemple (textuel) a importer dans SysON pour valider les extractions.
// Il correspond au modele synthetique des tests : 2 Parts connectees, 1 connexion, 1 flux.
// NB : syntaxe ecrite a la main, non verifiee par un parseur SysML v2 ici. Si SysON la rejette,
// corrige-la dans l'editeur textuel de SysON puis relance probe_api.py.
package Demo {
    port def DataPort;
    item def Temperature;

    part def Sensor {
        out port dataOut : DataPort;
    }

    part system {
        part sensor1 : Sensor;
        part ctrl {
            in port dataIn : ~DataPort;
        }
        connection c1 connect sensor1.dataOut to ctrl.dataIn;
        flow c2 of Temperature from sensor1.dataOut to ctrl.dataIn;
    }
}
