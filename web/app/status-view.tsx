import Link from "next/link";
import { Brandbar } from "@/components/brandbar";
import { LearningArtwork } from "@/components/learning-artwork";
import { ChapterCarousel } from "@/components/chapter-carousel";
const SUBJECTS = [
  {
    subject: "mathematics",
    label: "Mathematics · Class 6",
    title: "Fractions",
    text: "Adding fractions with like and unlike denominators, with worked examples and gap routing.",
  },
  {
    subject: "english",
    label: "English · Class 6",
    title: "The Unlikely Best Friends",
    text: "The simple past: regular -ed, irregular verbs and time words, corrected kindly.",
  },
  {
    subject: "science",
    label: "Science · Class 6",
    title: "A Journey through States of Water",
    text: "Evaporation, with questions answered only from the lesson and real-life predictions.",
  },
];

export function StatusView() {
  return (
    <div className="home">
      <Brandbar>
        <nav aria-label="Account">
          <Link href="/login">Sign in</Link>
          <Link className="button" href="/signup">
            Sign up
          </Link>
        </nav>
      </Brandbar>
      <main>
        <section className="hero" aria-labelledby="hero-h">
          <div className="hero-copy">
            <p className="eyebrow">NCERT-aligned · Class 6 pilot</p>
            <h1 id="hero-h">Small steps. Big discoveries.</h1>
            <p>
              Explore fractions, past tense, and evaporation in English or Hindi. Practise, explain your thinking, and try a new challenge. Parents can follow the evidence of learning.
            </p>
            <div className="row-actions">
              <Link className="button big" href="/signup">
                Get your 1st Personal class for free
              </Link>
            </div>
          </div>
          <LearningArtwork />
        </section>

        <section className="band" aria-labelledby="how-h">
          <p className="eyebrow">How it works</p>
          <h2 id="how-h">Teaching, checking and reporting, kept honest</h2>
          <div className="tiles">
            <article className="tile">
              <p className="eyebrow">Learn</p>
              <h3>By voice or by typing</h3>
              <p>Children talk with the tutor, or type in text mode. Hinglish is fine, and they can switch language any time.</p>
            </article>
            <article className="tile">
              <p className="eyebrow">Check</p>
              <h3>Answers checked, never guessed</h3>
              <p>The server grades the child&apos;s own words. Mastery needs a right answer, a good explanation and a new problem.</p>
            </article>
            <article className="tile">
              <p className="eyebrow">Report</p>
              <h3>Progress parents can trust</h3>
              <p>Every figure shows what it counts and over which dates, with the records behind it. No data means “No data yet”.</p>
            </article>
          </div>
        </section>

        <section className="band grey" aria-labelledby="subjects-h">
          <p className="eyebrow">Lessons available now</p>
          <h2 id="subjects-h">Three subjects, one chapter each</h2>
          <p className="lede">Draft lessons written for this build, awaiting teacher review, each in English and Hindi.</p>
          <ChapterCarousel chapters={SUBJECTS} />
        </section>

        <section className="band" aria-labelledby="parents-h">
          <div className="split">
            <div>
              <p className="eyebrow">For parents</p>
              <h2 id="parents-h">See and hear verified progress</h2>
              <p className="lede">
                A dashboard per child, subject and time window, and a voice assistant that answers from the same figures.
                Schedule changes are saved only after you confirm.
              </p>
              <Link className="more-link" href="/signup">
                Create a guardian account
              </Link>
            </div>
            <div className="callout">
              <ul>
                <li>Each child signs in with their own username and password</li>
                <li>You set and reset it; you control the schedule</li>
                <li>Delete a child&apos;s data at any time</li>
              </ul>
            </div>
          </div>
        </section>


      </main>
    </div>
  );
}
