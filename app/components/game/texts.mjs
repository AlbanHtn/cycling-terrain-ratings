// Every text of the game, by language. A language is one column: the same keys, other words.
// A text with links is a list of strings and of [text, address].

const REPOSITORY = "https://github.com/AlbanHtn/cycling-terrain-ratings"
const LICENCE = `${REPOSITORY}/blob/main/app/data/LICENSE.md`

function clock(seconds) {
  return `+${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`
}

const outOf100 = (count) =>
  count === 0
    ? "moins de 1 chance sur 100"
    : `${count} ${count === 1 ? "chance" : "chances"} sur 100`

function gapSaid({ place, seconds }, level) {
  if (place === null) return "non classé"
  if (place === 1 || seconds === null) return ""
  return seconds === 0 ? level : clock(seconds)
}

export const TEXTS = {
  fr: {
    // place names, dates and stage labels are written by hand: the tables hold no place name
    stages: {
      "2019-tour-de-france-13": {
        name: "Le Tourmalet",
        question: "Qui gagne au Tourmalet\u00a0?",
        race: "Tour de France 2019, étape 14",
        terrain: "Montagne",
        day: "20 juillet 2019",
        // where the gaps on the line of a scenario come from
        lent: "d'une étape de montagne d'un grand tour précédent",
      },
      "2019-tour-de-france-10": {
        name: "Toulouse",
        question: "Qui gagne à Toulouse\u00a0?",
        race: "Tour de France 2019, étape 11",
        terrain: "Plat",
        day: "17 juillet 2019",
        lent: "d'une étape de plat d'un grand tour précédent",
      },
      "2019-tour-de-france-07": {
        name: "Saint-Étienne",
        question: "Qui gagne à Saint-Étienne\u00a0?",
        race: "Tour de France 2019, étape 8",
        terrain: "Vallonné",
        day: "13 juillet 2019",
        lent: "d'une étape vallonnée d'un grand tour précédent",
      },
    },
    number: (value) => new Intl.NumberFormat("fr-FR").format(value),

    title: "Choisis ton coureur. Vis le final.",
    promise: (draws) =>
      `Chaque départ lance un scénario tiré de ${draws} courses simulées ` +
      "à partir de vrais résultats.",
    card: ({ race, terrain }, riders) => `${race}. ${terrain}, ${riders} coureurs`,

    chancesGiven:
      "Les chances données par le modèle avant le départ, sans rien savoir de l'arrivée.",
    chance: outOf100,
    favourites: "Les huit favoris",
    another: "Un autre coureur",
    nobody: "Choisir dans la liste",
    option: (short, chance) => `${short}, ${chance}`,
    distance: "Distance",
    kilometres: (km) => `${km} km`,
    speed: "Vitesse",
    speeds: { normal: "Normale", fast: "Rapide", ultra: "Ultra" },
    launch: "Lancer le final",
    seeFinish: "Voir l'arrivée",

    watching: (short, km) =>
      `${short}, ${km === 1 ? "le dernier kilomètre" : `les ${km} derniers kilomètres`}`,
    views: { television: "Direct télé", helicopter: "Hélicoptère", map: "Carte" },
    view: (name) => `${name} du final simulé`,
    enlarge: (name) => `Agrandir\u00a0: ${name}`,
    pause: "Pause",
    resume: "Reprendre",
    skip: "Aller à l'arrivée",
    note: ({ lent }) =>
      "Simulation, pas la vraie course. L'ordre d'arrivée vient du modèle, " +
      `les écarts sur la ligne ${lent}. ` +
      "Le décor, la carte, les mouvements et les écarts avant la ligne sont mis en scène. " +
      "Sur la carte, un écart devient une distance à une vitesse supposée\u00a0; " +
      "les coureurs trop en retard attendent au pied de la route.",
    // written in the picture of the final
    tv: {
      simulation: "SIMULATION",
      arrival: "ARRIVÉE",
      remaining: (km) => {
        if (km <= 0) return "Arrivée"
        if (km < 1) return `Il reste ${Math.ceil(km * 100) * 10} m`
        const digits = { minimumFractionDigits: 1, maximumFractionDigits: 1 }
        return `Il reste ${new Intl.NumberFormat("fr-FR", digits).format(km)} km`
      },
      mark: (km) => (km < 0.999 ? `${Math.round(km * 1000)} m` : `${Math.round(km)} km`),
      // the first rider is always in the picture, so the rank is never 1
      offscreen: (short, rank, gap) => `◀ ${short} ${rank}e${gap ? `, ${gap}` : ""}`,
    },

    outcome: (short, place) =>
      place === 1 ? `${short} gagne\u00a0!` : `${short} finit ${place}e`,
    surprise: (short, often) =>
      `Surprise\u00a0: le modèle donnait à ${short} moins de 1 chance sur 100. ` +
      `Pris ensemble, les coureurs dans ce cas gagnent environ ${often}\u00a0fois sur 100.`,
    wouldWin: (short, count) =>
      `Selon le modèle, si on courait 100 fois, ${short} gagnerait ` +
      (count === 0 ? "moins d'une fois" : `environ ${count}\u00a0fois`),
    share: (kind, count) => `${kind}\u00a0: ${count === 0 ? "moins de 1" : count}`,
    shares: ["Victoire", "2e ou 3e", "4e à 10e", "Au-delà"],
    scenario: "Ton scénario",
    real: ({ day }) => `La vraie course, ${day}`,
    columns: ["Place", "Coureur", "Écart"],
    gap: (row) => gapSaid(row, "même temps"),
    // shorter in the tables, where two finishes share the width of a phone
    tableGap: (row) => gapSaid(row, clock(0)),
    given: (short, count) =>
      `Avant le départ, le modèle donnait à ${short} ${outOf100(count)}.`,
    provenance: ({ lent }) =>
      "Ton scénario est une simulation\u00a0: l'ordre d'arrivée vient du modèle, " +
      `les écarts ${lent}.`,
    replay: (name, seed, scenario) => `${name}, partie ${seed}, scénario ${scenario}`,
    again: "Relancer un autre scénario",
    change: "Changer de coureur",
    home: "Changer de course",

    independent: "Projet indépendant, sans lien avec les organisateurs.",
    credits: [
      [
        "Résultats\u00a0: ",
        ["UCI race results", "https://doi.org/10.17632/mkzht8948x"],
        " de Jesse Korf, ",
        ["CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"],
        ". ",
        ["Liste des modifications", LICENCE],
        ".",
      ],
      [
        "Dates, numéros et types d'étape\u00a0: contributeurs de ",
        ["Wikipédia en anglais", "https://en.wikipedia.org"],
        ", ",
        ["CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/"],
        ". ",
        ["Pages et versions lues", LICENCE],
        ".",
      ],
      [["Code et décisions", REPOSITORY], "."],
    ],
  },
}
