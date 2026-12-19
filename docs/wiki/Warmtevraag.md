# Temperatuur, warmtevraag en storingen in 1.6.4

[English](https://github.com/deWethouder/ha-evohome-controller/wiki/Heat-demand) · **Nederlands**

[Wiki](https://github.com/deWethouder/ha-evohome-controller/wiki/Start-NL) · [Pakketten](https://github.com/deWethouder/ha-evohome-controller/wiki/Pakketten) · [Overdracht](https://github.com/deWethouder/ha-evohome-controller/wiki/Overdracht)

## Van meting naar lokaal doel

| Invoer | Geldigheid en keuze |
| --- | --- |
| Vervangende HA-voeler | Waarde in °C, laatste HA-rapportage hoogstens 1.200 s oud. Een nieuwe rapportage hoeft geen nieuwe fysieke meting te zijn. |
| Enkele RF-voeler | Gekoppelde bron met maximaal 3.900 s oude 30C9. Voor lokale regeling telt −5 tot 40 °C. |
| Meerdere HR92's in één zone | Buiten de vervangende zone het rekenkundig gemiddelde van de geldige knopmetingen, afgerond op twee decimalen. De nieuwste deelnemer bepaalt het getoonde tijdstip. Controleer ook `knoppen_zonder_meting`. |
| Raam | Een HR92-melding geldt minder dan 3.600 s. Extra HA-contacten volgen hun actuele aan/uit-toestand. Eén open bron overheerst. Zonder open bron en met een onbekende bron of zonder bronnen is de raamsensor onbekend. |
| Schema | Maandag is dag 0. De laatste geldige wisseling werkt door over middernacht en de weekgrens. Niet-bestaande lokale tijden bij de voorjaarswisseling worden overgeslagen. |
| Lokale handbediening | Alleen bij actieve zender, geldige meting en gesloten of niet als open gemeld raam. Een nieuw doel vervalt bij de eerstvolgende wisseling of na vier uur. Terugzetten naar Schema wist de lokale wijziging. |

Een open raam dwingt lokaal 5 °C af. Bij sluiten kan een nog geldige lokale wijziging terugkeren. Vraagberichten van vóór de sluiting of lokale hervatting worden gefilterd. Een oude 3150 kan dus niet direct via die route opnieuw warmte vragen.

## Van HR92 naar systeemvraag

De doorgegeven waarde is het **maximum** van de geldige knopvragen. De code telt geen percentages op en mengt de HCE80-vraag niet bij. `radiator_demand.calculate` past per knop de volgende filters toe.

1. Zoek de gekoppelde zone. Verwerp een ontbrekende kamer, open raam of ontbrekende actuele temperatuur.
2. Controleer de 3150-waarde op 0–100% en een leeftijd van 0 tot minder dan 1.200 s.
3. Bij één knop valt een positieve vraag weg zodra de meting het doel bereikt of overschrijdt. Bij meerdere knoppen moet de betrokken knop een geldige eigen temperatuur hebben en moet de vraag van op of na de doelwijziging zijn. Het gemiddelde onderdrukt dan niet zelfstandig de vraag.
4. Bij een handmatig doel vervallen vragen die ouder zijn dan de wijziging. Zonder geldige vragen is de uitkomst nul.

**Rekenvoorbeeld.** Zone A meldt `3150 002 0064` (50%), Zone B `3150 002 0196` (75%). Als beide geldig zijn, volgt `0008 002 FC96`. Gaat bij B het raam open, dan blijft `FC64` over. Valt ook A weg, dan probeert HA bij openstaande vraag `FC00` te sturen. De HCE80 kan intussen zelf warmte blijven vragen.

## Verzending en nulmelding

| Gebeurtenis | Gedrag van de code |
| --- | --- |
| Start | Vereist een actieve lokale zender, gekoppeld relais en knoppen. De proef duurt maximaal 180 s volgens de monotone klok. Afhandeling gebeurt bij een update. |
| Positieve vraag | Eerst `radiator_pending` opslaan. Controle op een teruggekeerde EvoTouch vóór publicatie. Bij gelijke positieve waarde herhalen na 300 s, bij gewijzigde positieve waarde minstens 30 s tussen bevestigde uitzendingen. |
| Vraag verdwijnt | Bij openstaande melding volgt nul zonder de gebruikelijke positieve wachttijd. Zonder openstaande melding hoeft HA geen nul te publiceren. |
| Echo | Maximaal 12 controles met telkens 250 ms wachttijd plus leestijd. Exacte echo van nul wist de opgeslagen verplichting. De vraagupdate heeft een eigen time-out van 6 s. |
| Geen echo | Proef stopt, continue doorgifte wordt bij een verlopen echolus uitgeschakeld. Bij ontbrekende bevestiging geldt een herhaalgrens van 15 s. Een uitzondering in de update geeft status storing en wist de laatst bevestigde waarde. |
| Stop of ontladen | Bij een openstaande melding probeert de regeling nul te sturen. Bij actieve EvoTouch wordt deze zendroute geblokkeerd. In volgstand wordt de lokale verplichting gewist. Een crash, ontbrekende gateway of terugkerende controller kan een bevestigde nul verhinderen. |

De proefduur en de nulmelding zijn softwaregedrag. Controleer bij onverwachte warmte altijd de fysieke installatie. Wacht bij een onveilige situatie niet op een nieuwe softwarepoging.

## Wat meet de passieve lezer?

`reader.analyze` verwerkt maximaal een uur plus 1.200 s voorgeschiedenis. Gelijke waarnemingen op hetzelfde tijdstip worden samengevoegd. Tegenstrijdige waarden op dezelfde bron en tijd maken die waarneming onbekend. Een eerste positieve waarde zonder voorafgaande nul telt niet als start. Een gat van meer dan 1.200 s of een ongeldige waarde onderbreekt de keten.

- **Verdeler**. Aantal stijgende overgangen in het laatste uur en mediane tijd tussen opeenvolgende starts indien er minstens twee zijn.
- **Relais**. Aantal starts en de mediane duur van volledig waargenomen aan-perioden die in het uur eindigen. De derde byte van 3EF0 wordt hiervoor niet gebruikt.
- **Tijdverband**. `observations.decode` zoekt bij een relaisverandering naar de laatste controller- en verdelervraag van maximaal twee seconden daarvoor met dezelfde aan/uit-strekking. Beide, één of geen kunnen overeenkomen. De decoder bewaart maximaal veertig recente veranderingen in het resultaat. Toeschrijving aan één oorzaak is daarmee niet bewezen.

| Symptoom | Eerst onderzoeken |
| --- | --- |
| Doel zichtbaar maar geen temperatuur | Leeftijd, juiste RF-index, gekozen bron, ontbrekende knopmetingen en °C-eenheid |
| Wel 3150 maar geen doorgifte | Zonebyte, derde adres, tijd sinds doelwijziging, raamstatus, actuele regelaar en schakelaar |
| Echo aanwezig, relais blijft uit | Binding, overige installatievoorwaarden en afzonderlijke 3EF0-terugmelding |
| Nul bevestigd, relais blijft aan | Zelfstandige verdelervraag, andere regelaars, ouderdom van feedback en fysieke installatie |
| Status gepauzeerd | Controleer logtoegang en -rotatie, MQTT, klok en actuele RAMSES CC-status. Bouw veilig af volgens de [herstelprocedure](https://github.com/deWethouder/ha-evohome-controller/blob/main/README.nl.md#controle-en-herstel). |

Bronnen zijn `local_zones.py`, `equipment.py`, `radiator_demand.py`, `binary_sensor.py`, `reader.py` en `observations.py`. Voor offline voorbeelden zie `test_packets.py` en `test_reader.py`.
