// Original course artwork; see docs/learning-visuals.md for provenance.
import { words } from "@/lib/journey";

const COURSES: Record<string, { image: string; title: [string, string]; description: [string, string] }> = {
  mathematics: {
    image: "/courses/maths-visual.svg",
    title: ["Make sense of fractions", "भिन्नों को समझें"],
    description: [
      "Build confidence with equivalent fractions and addition, one worked example at a time.",
      "उदाहरणों के साथ समतुल्य भिन्न और भिन्नों का जोड़ सीखें।",
    ],
  },
  english: {
    image: "/courses/english-visual.webp",
    title: ["Tell a story in the past", "बीते समय की बात कहें"],
    description: [
      "Explore regular verbs, irregular verbs, and the words that bring past events to life.",
      "नियमित और अनियमित क्रियाओं से बीती घटनाओं के बारे में बोलना सीखें।",
    ],
  },
  science: {
    image: "/courses/science-visual.webp",
    title: ["Discover the science of water", "पानी के विज्ञान को जानें"],
    description: [
      "Find out how evaporation works and connect your discoveries to everyday life.",
      "वाष्पीकरण को समझें और रोज़मर्रा की ज़िंदगी से उसका संबंध जानें।",
    ],
  },
};

export function courseInfo(subject: string, locale = "en-IN") {
  const course = COURSES[subject];
  if (!course) return { image: null, title: subject, description: "" };
  return {
    image: course.image,
    title: words(locale, ...course.title),
    description: words(locale, ...course.description),
  };
}
