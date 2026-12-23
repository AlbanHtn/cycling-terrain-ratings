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

const in100 = (count) =>
  count === 0
    ? "less than 1 chance in 100"
    : `${count} ${count === 1 ? "chance" : "chances"} in 100`

function ordinal(place) {
  const tens = place % 100
  const last = tens > 10 && tens < 14 ? 0 : place % 10
  return `${place}${["th", "st", "nd", "rd"][last] ?? "th"}`
}

function gapSaid({ place, seconds }, level, unplaced) {
  if (place === null) return unplaced
  if (place === 1 || seconds === null) return ""
  return seconds === 0 ? level : clock(seconds)
}

// where the pages of the app that say more are, whatever the language: they are in English
const APP = "https://cycling-terrain-ratings.streamlit.app"
const PAGES = [
  ["Race", `${APP}/course`],
  ["Stage race", `${APP}/stage_race`],
  ["Reliability", `${APP}/reliability`],
]

export const TEXTS = {
  fr: {
    language: "fr",
    other: { language: "en", name: "English" },
    // place names, dates and stage labels are written by hand: the tables hold no place name
    stages: {
      "2019-tour-de-france-13": {
        name: "Le Tourmalet",
        question: "Qui gagne au Tourmalet\u00a0?",
        race: "Tour de France 2019, étape 14",
        terrain: "Montagne",
        day: "20 juillet 2019",
        // where the gaps on the line of a scenario come from
        lent: "sur une étape de montagne d'un grand tour précédent",
      },
      "2019-tour-de-france-10": {
        name: "Toulouse",
        question: "Qui gagne à Toulouse\u00a0?",
        race: "Tour de France 2019, étape 11",
        terrain: "Plat",
        day: "17 juillet 2019",
        lent: "sur une étape de plat d'un grand tour précédent",
      },
      "2019-tour-de-france-07": {
        name: "Saint-Étienne",
        question: "Qui gagne à Saint-Étienne\u00a0?",
        race: "Tour de France 2019, étape 8",
        terrain: "Vallonné",
        day: "13 juillet 2019",
        lent: "sur une étape vallonnée d'un grand tour précédent",
      },
    },
    number: (value) => new Intl.NumberFormat("fr-FR").format(value),

    title: "Choisis ton coureur. Vis le final.",
    promise: (draws) =>
      `Chaque départ lance un scénario tiré de ${draws} courses simulées ` +
      "à partir de vrais résultats.",
    claim:
      "Un modèle qui tient compte du terrain prévoit mieux les étapes que les points marqués " +
      "sur 12 mois, sauf sur les étapes vallonnées, et je montre où ça casse.",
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
      "Simulation, pas la vraie course. L'ordre est tiré au sort selon les chances du modèle. " +
      `Les écarts viennent d'autres coureurs, ${lent}. Tout le reste est mis en scène.`,
    // what a screen reader is told during the final; `left` is said by `tv.mark`
    heard: (left, short, rank, gap) =>
      `Il reste ${left}. ${short} ${rank === 1 ? "1er" : `${rank}e`}${gap ? `, ${gap}` : ""}.`,
    yours: "ton coureur",
    hundred: "Sur 100 courses simulées",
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
      `Dans ce scénario, ${short} ` + (place === 1 ? "gagne\u00a0!" : `finit ${place}e`),
    surprise: (short, often) =>
      `Surprise\u00a0: le modèle donnait à ${short} moins de 1 chance sur 100. ` +
      "Mais, selon lui, tous les coureurs à moins de 1 chance sur 100 réunis gagneraient " +
      `environ ${often}\u00a0fois sur 100.`,
    wouldWin: (short, count) =>
      `Selon le modèle, si on courait 100 fois, ${short} gagnerait ` +
      (count === 0 ? "moins d'une fois" : `environ ${count}\u00a0fois`),
    share: (kind, count) => `${kind}\u00a0: ${count === 0 ? "moins de 1" : count}`,
    shares: ["Victoire", "2e ou 3e", "4e à 10e", "Au-delà"],
    scenario: "Ton scénario",
    real: ({ day }) => `La vraie course, ${day}`,
    columns: ["Place", "Coureur", "Écart"],
    gap: (row) => gapSaid(row, "même temps", "non classé"),
    // shorter in the tables, where two finishes share the width of a phone
    tableGap: (row) => gapSaid(row, clock(0), "non classé"),
    given: (short, count) =>
      `Avant le départ, le modèle donnait à ${short} ${outOf100(count)}.`,
    provenance: ({ lent }) =>
      "Ton scénario est une simulation\u00a0: l'ordre est tiré au sort selon les chances du " +
      `modèle, les écarts viennent d'autres coureurs, ${lent}.`,
    replay: (name, seed, scenario) => `${name}, partie ${seed}, scénario ${scenario}`,
    again: "Relancer un autre scénario",
    change: "Changer de coureur",
    home: "Changer de course",

    understand: "Comprendre le modèle",
    back: "Retour",
    // five questions and their answers; the figures are those of the report of the test season
    about: [
      [
        "Que veut dire «\u00a07 chances sur 100\u00a0»\u00a0?",
        "Si la même étape était courue 100 fois, ce coureur en gagnerait environ 7 et en perdrait 93. " +
          "Le favori perd donc le plus souvent. Une seule course ne dit pas si le modèle a raison " +
          "ou tort\u00a0: il faut en regarder beaucoup.",
      ],
      [
        "D'où viennent les chances\u00a0?",
        "Des résultats des courses masculines des deux premières divisions depuis 2010. Chaque " +
          "coureur a une note, corrigée selon le terrain\u00a0: plat, vallonné ou montagne. Elle monte quand il finit " +
          "devant de bons coureurs. Avant le départ, le modèle compare les notes de tous les partants. " +
          "Il ne connaît ni la forme du jour, ni la météo, ni les tactiques d'équipe.",
      ],
      [
        "Est-ce que ça marche\u00a0?",
        "Jugé une seule fois, sur une saison mise de côté\u00a0: 184 étapes de 2021 qui en suivent une " +
          "autre dans la course. Le futur vainqueur y avait reçu en moyenne 3,0 chances sur 100, " +
          "contre 2,1 avec un classement aux points des 12 derniers mois et 0,7 si tous les coureurs " +
          "se valaient. Les trois étapes du jeu sont de 2019\u00a0: une seule ne prouve rien.",
      ],
      [
        "Où se trompe-t-il\u00a0?",
        "Sur les étapes vallonnées, il ne fait pas mieux que le classement aux points. Et quand il " +
          "annonçait plus de 70\u00a0% de chances de finir dans les dix premiers, 81\u00a0% en moyenne, " +
          "c'est arrivé dans 74\u00a0% des 144 cas.",
      ],
      [
        "Qu'est-ce qui est inventé dans le final\u00a0?",
        "L'ordre d'arrivée est tiré au sort d'après les chances du modèle\u00a0; les écarts à la ligne " +
          "viennent d'une autre étape. Le décor, la carte et les mouvements sont inventés\u00a0: les " +
          "données ne contiennent que des arrivées. Sur la carte, un écart devient une distance à une " +
          "vitesse supposée, et les coureurs trop en retard attendent au pied de la route.",
      ],
    ],
    further: "Pour aller plus loin, en anglais\u00a0:",
    pages: PAGES,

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
  en: {
    language: "en",
    other: { language: "fr", name: "Français" },
    stages: {
      "2019-tour-de-france-13": {
        name: "Le Tourmalet",
        question: "Who wins at the Tourmalet?",
        race: "2019 Tour de France, stage 14",
        terrain: "Mountain",
        day: "20 July 2019",
        lent: "on a mountain stage of an earlier grand tour",
      },
      "2019-tour-de-france-10": {
        name: "Toulouse",
        question: "Who wins in Toulouse?",
        race: "2019 Tour de France, stage 11",
        terrain: "Flat",
        day: "17 July 2019",
        lent: "on a flat stage of an earlier grand tour",
      },
      "2019-tour-de-france-07": {
        name: "Saint-Étienne",
        question: "Who wins in Saint-Étienne?",
        race: "2019 Tour de France, stage 8",
        terrain: "Hilly",
        day: "13 July 2019",
        lent: "on a hilly stage of an earlier grand tour",
      },
    },
    number: (value) => new Intl.NumberFormat("en-GB").format(value),

    title: "Pick your rider. Live the finale.",
    promise: (draws) =>
      `Each start plays a scenario taken from ${draws} races simulated from real results.`,
    claim:
      "A model that accounts for terrain forecasts stages better than points scored over the " +
      "last 12 months, except on hilly stages, and I show where it breaks.",
    card: ({ race, terrain }, riders) => `${race}. ${terrain}, ${riders} riders`,

    chancesGiven: "The chances the model gave before the start, knowing nothing of the finish.",
    chance: in100,
    favourites: "The eight favourites",
    another: "Another rider",
    nobody: "Choose from the list",
    option: (short, chance) => `${short}, ${chance}`,
    distance: "Distance",
    kilometres: (km) => `${km} km`,
    speed: "Speed",
    speeds: { normal: "Normal", fast: "Fast", ultra: "Ultra" },
    launch: "Start the finale",
    seeFinish: "See the finish",

    watching: (short, km) =>
      `${short}, ${km === 1 ? "the last kilometre" : `the last ${km} kilometres`}`,
    views: { television: "Live TV", helicopter: "Helicopter", map: "Map" },
    view: (name) => `${name} of the simulated finale`,
    enlarge: (name) => `Enlarge: ${name}`,
    pause: "Pause",
    resume: "Resume",
    skip: "Go to the finish",
    note: ({ lent }) =>
      "A simulation, not the real race. The order is drawn at random from the model's chances. " +
      `The gaps come from other riders, ${lent}. Everything else is staged.`,
    heard: (left, short, rank, gap) =>
      `${left} to go. ${short} ${ordinal(rank)}${gap ? `, ${gap}` : ""}.`,
    yours: "your rider",
    hundred: "Out of 100 simulated races",
    tv: {
      simulation: "SIMULATION",
      arrival: "FINISH",
      remaining: (km) => {
        if (km <= 0) return "Finish"
        if (km < 1) return `${Math.ceil(km * 100) * 10} m to go`
        const digits = { minimumFractionDigits: 1, maximumFractionDigits: 1 }
        return `${new Intl.NumberFormat("en-GB", digits).format(km)} km to go`
      },
      mark: (km) => (km < 0.999 ? `${Math.round(km * 1000)} m` : `${Math.round(km)} km`),
      offscreen: (short, rank, gap) => `◀ ${short} ${ordinal(rank)}${gap ? `, ${gap}` : ""}`,
    },

    outcome: (short, place) =>
      `In this scenario, ${short} ` + (place === 1 ? "wins!" : `finishes ${ordinal(place)}`),
    surprise: (short, often) =>
      `Surprise: the model gave ${short} less than 1 chance in 100. ` +
      "But by its own count, all the riders given less than 1 in 100, taken together, would win " +
      `about ${often}\u00a0times out of 100.`,
    wouldWin: (short, count) =>
      `According to the model, if this were raced 100 times, ${short} would win ` +
      (count === 0 ? "less than once" : count === 1 ? "about once" : `about ${count}\u00a0times`),
    share: (kind, count) => `${kind}: ${count === 0 ? "less than 1" : count}`,
    shares: ["Win", "2nd or 3rd", "4th to 10th", "Lower"],
    scenario: "Your scenario",
    real: ({ day }) => `The real race, ${day}`,
    columns: ["Place", "Rider", "Gap"],
    gap: (row) => gapSaid(row, "same time", "not classified"),
    tableGap: (row) => gapSaid(row, clock(0), "not classified"),
    given: (short, count) => `Before the start, the model gave ${short} ${in100(count)}.`,
    provenance: ({ lent }) =>
      "Your scenario is a simulation: the order is drawn at random from the model's chances, " +
      `the gaps come from other riders, ${lent}.`,
    replay: (name, seed, scenario) => `${name}, game ${seed}, scenario ${scenario}`,
    again: "Play another scenario",
    change: "Change rider",
    home: "Change race",

    understand: "Understand the model",
    back: "Back",
    about: [
      [
        "What does “7 chances in 100” mean?",
        "If the same stage were raced 100 times, this rider would win about 7 and lose 93. " +
          "So the favourite loses most of the time. One race does not tell whether the model is right " +
          "or wrong: it takes many.",
      ],
      [
        "Where do the chances come from?",
        "From the results of men's races in the top two divisions since 2010. Each rider has a " +
          "rating, adjusted to the terrain: flat, hilly or mountain. It rises when they finish ahead of " +
          "good riders. Before the start, the model compares the ratings of everyone in the race. " +
          "It knows nothing of their form on the day, the weather or team tactics.",
      ],
      [
        "Does it work?",
        "Judged once, on a season set aside: 184 stages of 2021 that follow another stage of the same " +
          "race. The rider who went on to win had been given 3.0 chances in 100 on average, against " +
          "2.1 with a points ranking over the last 12 months and 0.7 if all riders were equal. The " +
          "three stages of the game are from 2019: one alone proves nothing.",
      ],
      [
        "Where does it go wrong?",
        "On hilly stages it does no better than the points ranking. And when it announced more than " +
          "a 70% chance of finishing in the first ten, 81% on average, it happened in 74% of the 144 " +
          "cases.",
      ],
      [
        "What is made up in the finale?",
        "The finishing order is drawn at random from the model's chances; the gaps on the line come " +
          "from another stage. The scenery, the map and the movements are made up: the data hold " +
          "finishes only. On the map, a gap becomes a distance at an assumed speed, and riders too " +
          "far behind wait at the foot of the road.",
      ],
    ],
    further: "To go further, all in English:",
    pages: PAGES,

    independent: "An independent project, not affiliated with the organisers.",
    credits: [
      [
        "Results: ",
        ["UCI race results", "https://doi.org/10.17632/mkzht8948x"],
        " by Jesse Korf, ",
        ["CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"],
        ". ",
        ["Changes made", LICENCE],
        ".",
      ],
      [
        "Dates, stage numbers and types: contributors to ",
        ["English Wikipedia", "https://en.wikipedia.org"],
        ", ",
        ["CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/"],
        ". ",
        ["Pages and versions read", LICENCE],
        ".",
      ],
      [["Code and decisions", REPOSITORY], "."],
    ],
  },
}
