// Every text of the game, by language. A language is one column: the same keys, other words.
// A text with links is a list of strings and of [text, address].

const REPOSITORY = "https://github.com/AlbanHtn/cycling-terrain-ratings"
const LICENCE = `${REPOSITORY}/blob/main/app/data/LICENSE.md`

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
      },
    },
    number: (value) => new Intl.NumberFormat("fr-FR").format(value),

    title: "Choisis ton coureur. Vis le final.",
    promise: (draws) =>
      `Chaque départ lance un scénario différent, tiré de ${draws} courses simulées ` +
      "à partir de vrais résultats.",
    card: ({ race, terrain }, riders) => `${race}. ${terrain}, ${riders} coureurs`,

    chancesGiven:
      "Les chances données par le modèle avant le départ, sans rien savoir de l'arrivée.",
    chance: (count) =>
      count === 0
        ? "moins de 1 chance sur 100"
        : `${count} ${count === 1 ? "chance" : "chances"} sur 100`,
    favourites: "Les huit favoris",
    another: "Un autre coureur",
    nobody: "Choisir dans la liste",
    option: (short, chance) => `${short}, ${chance}`,
    distance: "Distance",
    kilometres: (km) => `${km} km`,
    speed: "Vitesse",
    speeds: { normal: "Normale", fast: "Rapide", ultra: "Ultra" },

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
