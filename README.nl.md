# Evohome Controller 1.6.4

[English](README.md) · **Nederlands**

Lokale Home Assistant-integratie voor een bestaande Evohome-installatie. Lees warmtevraag en relaisfeedback uit RAMSES-pakketten, beheer een weekprogramma per zone en laat Home Assistant desgewenst de zoneregeling overnemen. De fysieke EvoTouch krijgt voorrang zodra de integratie hem herkent.

**Begin met alle drie de schakelaars uit.** De lokale zender gebruikt het radioadres van de fysieke controller. Activeer hem pas wanneer de EvoTouch volledig stroomloos is, ook op accu. Een tweede zender met hetzelfde adres kan tegenstrijdige opdrachten veroorzaken. Ook de radiatorproef kan de verwarming werkelijk inschakelen.

[Protocolwiki in deze repository](docs/wiki/Start-NL.md) · [GitHub Wiki](https://github.com/deWethouder/ha-evohome-controller/wiki/Start-NL)
[Pakketten](docs/wiki/Pakketten.md) · [Overdracht](docs/wiki/Overdracht.md) · [Warmtevraag](docs/wiki/Warmtevraag.md)

![Weekprogramma met fictieve gegevens](docs/images/weekly-schedule.png)

De afbeeldingen tonen de Engelse interface met voorbeeldgegevens. De kaarten volgen de taal van de gebruiker.

## Openen in Home Assistant

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=deWethouder&repository=ha-evohome-controller&category=integration)
[![Integratie toevoegen](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=evohome_controller)

1. Controleer eerst de [vereisten](#vereisten). Configureer MQTT en [RAMSES CC](https://github.com/ramses-rf/ramses_cc) en verifieer of de zones en het pakketlog beschikbaar zijn.
2. Open de eerste knop met [HACS](https://www.hacs.xyz/) geïnstalleerd. Voeg de repository toe als **Integratie** en download Evohome Controller. Ontbreekt het voorstel? Voeg in HACS via het menu voor aangepaste repositories `https://github.com/deWethouder/ha-evohome-controller` toe als integratie.
3. Herstart Home Assistant. Open daarna de tweede knop voor de configuratie. Controleer sensoren en zone-indeling met de zender uit.

Zonder HACS kun je de [release downloaden](https://github.com/deWethouder/ha-evohome-controller/releases/latest) en de [handmatige installatie](#installatie) volgen.

## Welke regelaar is actief?

```mermaid
flowchart TD
    A[EvoTouch-verkeer ontvangen] --> B[HA volgt de EvoTouch]
    B --> C[HA geeft wijzigingen door]
    B --> D{Blijft een antwoord uit?}
    D -->|Nee| B
    D -->|Ja| E{Radio en overname gecontroleerd?}
    E -->|Nee| B
    E -->|Ja| F[HA regelt de zones lokaal]
    F -->|EvoTouch weer herkend| B
```

[Protocol en controles](docs/wiki/Overdracht.md) · [Pakketvoorbeelden](docs/wiki/Pakketten.md) · [Warmtevraag en storingen](docs/wiki/Warmtevraag.md)

## Wat regelt welk onderdeel?

| Toestand | Gedrag |
| --- | --- |
| Lokale zoneregeling uit | Pakketlog lezen, sensoren bijwerken en schema bewerken. Klimaatbediening is dan niet beschikbaar. Een openstaande nulmelding kan nog worden verzonden. |
| EvoTouch regelt | Bij ingeschakelde regeling volgt HA de fysieke controller. Wijzigingen gaan via RAMSES CC. HA kan modusvragen en bij terugkeer eerder ontvangen temperatuurberichten sturen. Na radiostilte kan HA automatisch overnemen. |
| Home Assistant actief | HA publiceert synchronisatie, doelen en beschikbare temperaturen. De HR92-knoppen bepalen zelf hun vraag. |
| Radiatorvraag of proef | Alleen bij actieve lokale regeling kan HA de hoogste geldige radiatorvraag als systeemvraag uitzenden. De HCE80 blijft verantwoordelijk voor zijn eigen vraag. |

De regeling geeft geen rechtstreeks schakelcommando aan het ketelrelais. Een BDR91 kan wél op de systeemvraag reageren. Een radio-echo bevestigt alleen de terugmelding van de gateway. Controleer apart het relais, de ketel en de warmteafgifte. Laat installatiebeveiligingen, vorstbeveiliging en een onafhankelijke herstelmogelijkheid intact. De simulatiemodellen in de bron begrenzen de werkelijke ketelstarts niet.

## Vereisten

Door de beheerder **werkend geteste combinatie** voor de bronversie 1.6.3. Dit zijn geen minimumversies.

| Onderdeel | Versie of eis |
| --- | --- |
| Evohome Controller | 1.6.3 |
| Home Assistant Core | 2026.12.2 |
| RAMSES CC | 0.61.4, domein `ramses_cc` |
| RAMSES RF | `ramses-rf==0.61.4` in de RAMSES-stack |
| MQTT | Werkende HA-integratie `mqtt`, broker en bidirectionele RAMSES-gateway met de hieronder beschreven berichtindeling. Geen specifieke broker- of firmwareversie vastgelegd. |
| Interface | Standaard HA-frontend met `frontend`, `panel_custom` en `lovelace` voor de geïntegreerde bediening. |

Het manifest vereist `mqtt` en `ramses_cc`. De drie interfaceonderdelen staan bij `after_dependencies` voor de laadvolgorde. Er zijn geen eigen pip-vereisten. Gebruik de Python-omgeving van HA. De code gebruikt onder meer `asyncio.timeout`, `last_reported` en interne Lovelace-API's. Controleer compatibiliteit bij upgrades. Een losse RAMSES-bibliotheek vervangt de HA-integratie niet.

## Installatie

1. Maak een herstelbare HA-back-up. Controleer tijdzone, klok en werking van de bestaande fysieke regeling. Noteer de zone-indeling en het gewenste programma lokaal.
2. Configureer MQTT en RAMSES CC in HA. Controleer dat RAMSES CC geladen is en dat de gateway, eigen controller, zones, sensoren en knoppen correct zijn gekoppeld. Deze integratie voert geen binding uit.
3. Controleer in de configuratie van RAMSES CC de onderstaande gegevens. Dit zijn velden die de integratie leest, geen YAML-fragment voor Evohome Controller.
4. Kopieer **de volledige map** [custom_components/evohome_controller](custom_components/evohome_controller) naar `<config>/custom_components/evohome_controller/`. Controleer dat `manifest.json`, de JS-bestanden, `brand/` en `translations/` direct in die map staan. Er is geen extra projectmap, externe meetservice of handmatige dashboardresource nodig.
5. Herstart HA. Kies **Instellingen → Apparaten & diensten → Integratie toevoegen → Evohome Controller**. Er is één configuratie per HA-installatie. Bij één gevonden controller gaat de wizard direct door. Controleer ook dan of de weergegeven zones van jou zijn.
6. Kies de zone waarvan de EvoTouch de voeler was en een bestaande onafhankelijke HA-sensor met apparaatklasse `temperature` en eenheid `°C`. De wizard vraagt altijd één vervanger. Herstel overige ontbrekende voelers eerst in RAMSES CC. Controleer dat de waarde numeriek is en tijdig wordt bijgewerkt.

| RAMSES CC-veld | Verwachting |
| --- | --- |
| `mqtt_use_ha`, `mqtt_hgi_id`, `mqtt_topic` | HA MQTT actief, gatewayadres met prefix `18:` en zes cijfers, niet-lege basis zonder wildcards. De integratie voegt zelf `/<gateway>/rx` en `/<gateway>/tx` toe. |
| `packet_log.packet_log_path` | Vanuit HA leesbare map met actief bestand `packet_log.log`. Relatieve paden beginnen in de configuratiemap. `packet_log_prefix` ontbreekt of is `packet_log`. Zorg voor tijdstempels met tijdzone, negatieve RSSI bij ontvangst en `...` bij zendecho. |
| `schema` en actief clientschema | Eigen `01:`-controller met `zones` van `00` t/m `0B`. Geconfigureerde velden krijgen voorrang. Markeer vreemde controllers met `_owner: other`. Controleer ook ongemarkeerde controllers. |
| Zone | `_name` of `name`, `sensor` en `actuators`. Elke HR92 (`04:`) mag maar één keer voorkomen. |
| Installatie | Optioneel precies één eigen `02:` met `_owner: me` voor de verdeler. Voor radiatorvraag zijn knoppen en een correct gekoppeld relais in `system.appliance_control` nodig. |

Beperk MQTT-toegang, vooral schrijven op de zendtopic, tot vertrouwde clients. Pakketlogs, entiteitsattributen en HA-opslag kunnen adressen, namen en gebruikspatronen bevatten. Publiceer ze niet.

## Bediening zonder dashboard

Ga naar **Instellingen → Apparaten & diensten → Evohome Controller → Configureren**. Gebruik voor bediening de entiteiten van de integratie of **Ontwikkelaarstools → Acties**. Selecteer de werkelijke entiteit uit de lijst. HA bepaalt de entiteits-ID bij installatie.

- **Weekprogramma**. Elke zone begint elke dag om 00:00 op **5 °C**. Voer per dag 1–8 momenten in, minimaal 10 minuten uiteen, ook over de weekgrens. Kies 5–22 °C in halve graden. Kopieer een dag of een week alleen naar doelen die overschreven mogen worden. Controleer alle zeven dagen. Het HA-programma wordt niet naar het weekgeheugen van de EvoTouch gekopieerd.
- **Sensor en ramen**. Wijzig de vervangende sensor via Configureren. Voeg per zone externe `binary_sensor`- of `input_boolean`-contacten toe. Aan betekent open. HR92-meldingen tellen automatisch mee. Eén bekende open bron zet het lokale doel op 5 °C en onderdrukt radiatorvraag uit die zone. Onbekend blokkeert op zichzelf niets. Controleer bronstatus en herstel na sluiten. Dit is geen fysieke raamvergrendeling op de EvoTouch.
- **Apparatuur**. Koppel desgewenst ketelstatus, brandervermogen, aanvoer, retour en pompsnelheid voor weergave.
- **Klimaat**. Gebruik `climate.set_temperature` met bijvoorbeeld `temperature: 19.5` voor Zone A. Lokaal geldt dit tot de volgende wisseling of maximaal vier uur. Kies `climate.set_preset_mode` met `preset_mode: Schema` om te herstellen. Tijdens volgen gaan wijzigingen naar de EvoTouch. Controleer `wijziging_in_afwachting` en de teruggelezen modus.
- **Schakelaars**. Gebruik `switch.turn_on` en `switch.turn_off` voor **Evohome lokale zoneregeling**, **Evohome radiatorvraag BDR91** en **Evohome radiatorproef 3 minuten**. De proef en continue doorgifte sluiten elkaar uit. De proef geeft alleen bestaande geldige vraag door.

Als het pad vrij is, verschijnt ook **Evohome Controller** op `/evohome-lokaal` met Kamers, Weekschema en Instellingen. De editor vereist beheerdersrechten. Bij een bezet pad blijft het bestaande dashboard staan.

![Optionele raamcontacten en ketelmetingen](docs/images/settings.png)

## Controle en herstel

1. **Voor inschakelen**. Controleer met de EvoTouch actief of *Laatste bruikbare RF-melding*, verdelervraag en relaisfeedback waar aanwezig bijwerken. Controleer de metingen per zone bij de bron. Verifieer logs en MQTT in beide richtingen. Een ontbrekende meting stopt niet automatisch alle doelberichten.
2. **Overname onder toezicht**. Controleer het volledige HA-schema. Maak de EvoTouch stroomloos. Schakel alleen de lokale zoneregeling in. Eerdere ontvangst kan de volgstand nog actief houden. Controleer *Regelaar*, *Status*, *Actief schema*, `radio_echo` en `ontbrekende_metingen`. Verwacht bij lokale regeling `actief`, de juiste doelen en recente temperaturen. Controleer de werkelijke reactie per zone.
3. **Radiatoren**. Alleen als de fysieke installatie het toelaat, start de proef bij bestaande warmtevraag. Vergelijk `vraag_per_knop`, `laatste_opdracht_pct` en relaisfeedback. Controleer na afloop `nulmelding_nodig`. De verdeler kan nog zelfstandig warmte vragen.
4. **Terug naar EvoTouch**. Stop eerst proef en radiatorvraag met de gateway nog online. Controleer de nulmelding en fysieke situatie. Schakel de lokale regeling uit en controleer de status. Zet daarna de EvoTouch terug aan en controleer diens programma en alle zones. Bij twijfel over zenden, isoleer de HA-zendroute en herstel de installatie volgens de instructies van de fabrikant. Een stroom- of netwerkstoring garandeert geen nulmelding.

| Probleem | Controle en actie |
| --- | --- |
| Geen zones of laden mislukt | Controleer de geladen RAMSES CC-configuratie, eigenaarschap, dubbele knoppen, logpad en leesrechten. Het actieve logbestand moet al bestaan. |
| Wacht op RF of ontbrekende metingen | Controleer ontvangst van eigen apparaten, klok, laatste sensormelding, eenheid en zonebinding. Een echo telt niet als echte ontvangst voor de lokale regeling. |
| Gepauzeerd of geen radio-echo | Stop doorgifte. Controleer brokerrechten, topic, gateway, logrotatie en echoformaat. Verifieer fysiek of er nog warmte wordt gevraagd. |
| Verkeerde regelaar of onverwachte terugkeer | Schakel de lokale regeling uit na veilige afbouw. Controleer op een tweede zender en ontvangstverlies. Zie de [overdrachtsregels](docs/wiki/Overdracht.md). |
| Bewerkingsconflict of ontbrekende kaart | Heropen de opties, controleer opgeslagen waarden en vernieuw de browser. Gebruik bij dashboardproblemen de integratieopties. |

HA bewaart schema, handmatige wijzigingen, overdrachtsstatus en schakelaars in `.storage/evohome_controller.local_control`. Na een herstart kan de zender weer actief worden. **Verwijderen van de integratie wist deze opslag.** Bewaar eerst een back-up. Bij een gewijzigde topologie of oude configuratie zonder zones, bouw veilig af en configureer opnieuw. Bewerk de opslag niet handmatig. Herstel bij een mislukte upgrade de vorige component en bijpassende HA-back-up met de zendroute geblokkeerd tot de rollen gecontroleerd zijn.

## Offline controleren

Voer deze opdracht uit in de hoofdmap met Python 3.11 en IANA-tijdzonegegevens.

```sh
python3.11 -B -m unittest discover -s tests
```

De tests gebruiken fictieve apparaten, tijdelijke bestanden en nagebootste HA- en MQTT-functies. Ze toetsen onder meer logrotatie, zomertijd, pakketopbouw, overdracht en radiatorvraag. Ze testen geen fysieke installatie of HA-frontend.

## Afbakening van deze uitgave

De export is gericht op nieuwe installaties. Vaste adressen, privévergelijkingssensoren, de installatiespecifieke migratie en de daaraan gekoppelde Recorder-meetdienst zijn weggelaten. De labels en kaartnamen zijn generiek. Namen van zones komen bij installatie uit het eigen RAMSES-schema. Beide JS-assets `panel.js` en `extras.js` zijn meegeleverd. De huidige dashboardregistratie gebruikt `week.js`.

Er is geen afzonderlijke opensourcelicentie toegekend.
