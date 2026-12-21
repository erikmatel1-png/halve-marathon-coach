# Halve marathon coach

Persoonlijke hardloop-app richting de halve marathon van zondag 11 april 2027 (doel onder 1:45:00), met de 10 mijl van Haaksbergen op 21 maart als tussendoel.

## Wat erin zit

- **Vandaag:** aftelklok, de trainingen van deze week met wat je echt liep (tempo, hartslag, cadans tegen het doel) en je doelen in één oogopslag.
- **Schema:** het 16-wekenschema (21 dec 2026 t/m 11 apr 2027). Runs uit Strava worden automatisch aan trainingen gekoppeld; je kunt ook zelf afvinken of overslaan.
- **Trends:** kilometers en gemiddelde hartslag per week, maand of jaar, met de doel-km uit het schema vooruit.
- **Hartslag:** tijd per zone per week, meters per hartslag als maat voor je aerobe vorm, en je zones.
- **Vergelijken:** opbouw naar je hoofdwedstrijd in 2024, 2025, 2026 en 2027, cijfers per jaar, records tegen je doelen en twee runs naast elkaar.
- **Doelen:** je intenties en doelen, die de hele app gebruikt.

## Hoe het werkt

`index.html` is de hele app: één bestand met CSS, JavaScript en een momentopname van je runs (`data/runs.json` is dezelfde data los).

De live Strava-koppeling en het opslaan van doelen werken als Claude-artifact op claude.ai, want daar gebruikt de pagina je eigen Strava-connector. Open je `index.html` los in een browser, dan werkt alles op de momentopname en worden doelen alleen in die browser bewaard.
