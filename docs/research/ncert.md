# NCERT textbook mapping for the BoloGuru seed topics

Research date: 2026-11-27. Every fact below comes from ncert.nic.in and was accessed on 2026-11-27. This file holds metadata only: titles, codes, editions, chapter numbers and titles, section-heading names and page locations. No textbook prose or images are copied.

## 1. Method and sources

1. **Which books are current.** I downloaded `https://ncert.nic.in/textbook.php` (accessed 2026-11-27). Its inline JavaScript holds the Class → Subject → Book dropdown data. Each book has a display title and a link of the form `textbook.php?<code>=0-<n>`, where `<code>` is the book code and `<n>` is the number of chapters. I parsed that data for Classes 4–10 (Mathematics, English, Science, and The World Around Us, which is the Class 4–5 science-type subject). Books that the page source has **commented out**, such as *Math-Magic*, *Marigold*, *Honeysuckle*, the old Class 6 *Science* and the Class 9 *Moments*, no longer appear in the live listing, so I treat them as retired.
2. **Book PDFs.** The same JavaScript builds the PDF links as `https://ncert.nic.in/textbook/pdf/<code>ps.pdf` (prelims: imprint page and Contents) and `https://ncert.nic.in/textbook/pdf/<code>NN.pdf` (chapter or unit NN). For every candidate book I downloaded the prelims PDF and extracted its text locally with `pypdf`, to read the edition/reprint imprint and the Contents page. I downloaded chapter PDFs where I needed chapter titles or topic evidence.
3. **Topic evidence.** I searched the extracted chapter text for section headings and keywords: fraction addition with unlike/different denominators; *past tense* / *simple past*; *evaporat\**. Below I record only where a heading or exercise appears (PDF page and printed book page), not its wording.
4. **Limitation.** Fetching `textbook.php?<code>=0-<n>` (for example `?fegp1=0-10`) with a plain HTTP client returned a generic NCERT page, not the book viewer, because that viewer is built client-side. Book-page URLs below are therefore cited as the links that the listing page's own JavaScript generates. The content itself was checked through the PDFs, which download directly.
5. **Contents pages that are images.** Some Contents pages are images and yield no text: *Math-Mela* 4 and 5, *Our Wondrous World* 4 and 5, and *Santoor* 5 partly. For these, chapter titles were taken from page 1 of each chapter PDF.

Sources used (all accessed 2026-11-27):
- Listing: https://ncert.nic.in/textbook.php
- Prelims PDFs: `https://ncert.nic.in/textbook/pdf/{demm1,eemm1,fegp1,gegp1,gegp2,hegp1,hegp2,iemh1,iemh2,jemh1,desa1,eesa1,fepr1,gepr1,hepr1,iebe1,jeff1,jefp1,jewe2,deev1,eeev1,fecu1,gecu1,hecu1,iesc1,jesc1}ps.pdf`
- Chapter PDFs, all text-scanned:
  - Mathematics: demm101–114, eemm101–115, fegp107, gegp108, hegp201
  - English: desa101–112, eesa101–110, fepr101–105, gepr101–105, hepr101–105, iebe101–108, jeff101–109, and jewe201–203, 205–208 (jewe204 and jewe209 returned HTTP 404)
  - Science and EVS: deev101–110, eeev101–110, fecu101–112, gecu101–112, hecu101–113, iesc101–113
- I also confirmed that fegp101–110 exist: each starts with `%PDF`.

## 2. Candidate books per subject (current listing, Classes 4–10, English medium)

The "Book page" column is the link the listing page generates: `https://ncert.nic.in/textbook.php?<code>=0-<n>`. Hindi-medium titles are as they appear, transliterated, in the English-UI listing.

### 2a. Mathematics — adding fractions, including unlike denominators

| Class | Title (listing) | Code | Edition (prelims imprint) | Hindi-medium title (listing) | Topic evidence |
|---|---|---|---|---|---|
| 4 | Math-Mela | demm1 (0-14) | First Edition March 2025 (Chaitra 1947); pages footed "Reprint 2026-27" | Ganit Mela (dhmm1) | Ch 5 "Sharing and Measuring" covers halves and quarters as parts of a whole. No addition of fractions found. **Not a match.** |
| 5 | Math-Mela (prelims ISBN line says "Maths Mela") | eemm1 (0-15) | First Edition June 2025 (Ashadha 1947); Reprinted Feb 2026 | Ganit-Mela (ehmm1) | Ch 2 "Fractions" ([eemm102.pdf](https://ncert.nic.in/textbook/pdf/eemm102.pdf)) has headings on equivalent fractions and on comparing fractions with the same denominator or the same numerator. It only adds unit fractions repeatedly. No unlike-denominator addition. **Weak or partial.** |
| 6 | **Ganita Prakash** | fegp1 (0-10) | First Edition Aug 2024 (Shravana 1946); Reprinted Dec 2024, Jan 2026; "Reprint 2026-27" | Ganita Prakash (Hindi) (fhgp1); Urdu: fugp1 | **Ch 7 "Fractions"**, §7.8 "Addition and Subtraction of Fractions", with a subheading on adding fractions with different fractional units or denominators. **Strong match.** |
| 7 | Ganita Prakash (Part I) / Ganita Prakash-II | gegp1 (0-8) / gegp2 (0-7) | I: First Ed. Apr 2025, Reprinted Jan 2026; II: First Ed. Oct 2025 | Ganita Prakash(Hindi) ghgp1; Ganita Prakash-II (Hindi) ghgp2 | Part I Ch 8 "Working with Fractions" covers §8.1 multiplication and §8.2 division of fractions. Addition is mentioned only in a history note. **Not the target.** |
| 8 | Ganita Prakash Part-I / Part-II | hegp1 (0-7) / hegp2 (0-7) | I: First Ed. Jul 2025, Reprinted Jan 2026; II: First Ed. Dec 2025 | Part-I (Hindi) hhgp1; Part-II (Hindi) hhgp2 | Part II Ch 1 "Fractions in Disguise" is about percentages. **Not a match.** |
| 9 | Ganita Manjari / Ganita Manjari PART-II | iemh1 (0-8) / iemh2 (0-6) | I: First Ed. Apr 2026; II: First Ed. Aug 2026 | Ganita Manjari (Hindi) ihmh1 | No chapter title for fractions; chapters were not text-scanned. |
| 10 | Mathematics | jemh1 (0-14) | First Ed. (date not extracted); Revised Ed. Oct 2022; latest reprint Dec 2025 | Ganit (jhmh1) | No chapter title for fractions. |

### 2b. English — simple past tense

None of the current English books has a dedicated grammar chapter. Grammar appears as exercises inside literature chapters or units.

| Class | Title | Code | Edition | Where past tense is explicitly taught (verified in chapter PDF) |
|---|---|---|---|---|
| 4 | **Santoor** | desa1 (0-12) | First Edition Mar 2025 (Phalguna 1946); a further imprint dated Jan 2026 (Pausha 1947; the "Reprinted" label was not extracted); "Reprint 2026-27" | **Ch 9 "Hekko"**, exercise D ([desa109.pdf](https://ncert.nic.in/textbook/pdf/desa109.pdf), PDF p.8 / book p.96) names the *past simple tense* and the *-ed* rule for verbs. Ch 6 "Braille" (desa106.pdf, book pp.61–62) teaches the past continuous; its teacher note asks teachers to revise the simple past. |
| 5 | Santoor | eesa1 (0-10) | First Ed. Jun 2025; Reprinted Jan 2026 | Only teacher notes refer to past-tense rules: Ch 3 "The Rainbow" and Ch 10 "Glass Bangles". Ch 10's exercise is on the **past perfect**. **Weak** for simple past. |
| 6 | Poorvi | fepr1 (0-5; 5 units) | First Ed. Jun 2024 (Jyaishtha 1946); Reprinted Mar 2025, Jan 2026 | **Unit 2 (Friendship), "The Unlikely Best Friends"**: a "Let us learn" item introduces three forms of past tense, including simple past ([fepr102.pdf](https://ncert.nic.in/textbook/pdf/fepr102.pdf), PDF p.10 / book p.48). |
| 7 | Poorvi | gepr1 (0-5) | First Ed. Mar 2025; Reprinted Jan 2026 | Unit 2 (Wit and Humour) has an exercise that identifies verbs in the simple past ([gepr102.pdf](https://ncert.nic.in/textbook/pdf/gepr102.pdf), PDF p.40, about book p.81). That page falls in the Contents page range of "Say the Right Thing" (pp.70–90). Unit 3 (gepr103) covers simple past vs past perfect. |
| 8 | Poorvi | hepr1 (0-5) | First Ed. May 2025; Reprinted Jan 2026 | Unit 4, "The Cherry Tree" ([hepr104.pdf](https://ncert.nic.in/textbook/pdf/hepr104.pdf), PDF pp.13–14 / book p.167): a fill-in exercise on simple past, past progressive and past perfect. |
| 9 | Kaveri | iebe1 (0-8) | First Edition Jan 2026 (Pausha 1947) | Ch 1 "How I Taught My Grandmother to Read" ([iebe101.pdf](https://ncert.nic.in/textbook/pdf/iebe101.pdf), book pp.15–16): simple past vs past perfect. |
| 10 | First Flight; Footprints Without Feet (supp. reader); Words and Expressions 2 (workbook) | jeff1 (0-9), jefp1 (0-9), jewe2 (0-9) | First Flight: First Ed. Feb 2007, Revised Ed. Oct 2022, latest reprint Oct 2025. W&E 2: First Ed. Jun 2019, latest reprint Dec 2025 | Past tense appears only incidentally (reported speech, a rewrite task in jewe205). No explicit simple-past teaching. **Not a match.** jewe204 and jewe209 returned 404. |

### 2c. Science — evaporation

| Class | Title (listing) | Code | Edition | Hindi-medium title (listing) | Topic evidence |
|---|---|---|---|---|---|
| 4 | Our Wonderous World (prelims spells it "Our Wondrous World") — The World Around Us | deev1 (0-10) | First Ed. Mar 2025; Reprinted Feb 2026 | Hamara Adhbhut Sansar (dhev1) | No occurrence of "evaporat*" in any chapter PDF. **Not a match.** |
| 5 | Our Wonderous World — The World Around Us | eeev1 (0-10) | First Ed. Jul 2025; Reprinted Feb 2026 | Hamara Adbhut Sansar (ehev1) | One occurrence, as an item in an exercise list (eeev103.pdf). **Weak.** |
| 6 | **Curiosity** | fecu1 (0-12) | First Edition Jul 2024 (Jyeshtha 1946); Reprinted Dec 2024, Jan 2026; "Reprint 2026-27" | Jigyasa (fhcu1); Urdu: Tajassus (fucu1) | **Ch 8 "A Journey through States of Water"** ([fecu108.pdf](https://ncert.nic.in/textbook/pdf/fecu108.pdf)). §8.1 "Investigating Water's Disappearing Act" introduces evaporation (PDF p.3 / book p.145). §8.5 "How can Water be Evaporated Faster or Slower?" is at PDF p.11 / book p.153. §8.6 "Cooling Effect" and §8.7 on clouds and rain follow. The word appears 49 times. **Strong match.** Ch 9 "Methods of Separation in Everyday Life" (fecu109.pdf) also treats evaporation as a separation method in its text, keyword list and exercises. |
| 7 | Curiosity | gecu1 (0-12) | First Ed. Apr 2025; Reprinted Jan 2026 | Jigyasa (ghcu1) | Ch 7 "Heat Transfer in Nature", §7.4 "Water Cycle" (gecu107.pdf, PDF p.10). Ch 5 "Changes Around Us: Physical and Chemical" mentions it once in passing. **Medium.** |
| 8 | Curiosity | hecu1 (0-13) | First Ed. Jun 2025; Reprinted Jan 2026 | Jigyasa (hhcu1) | Only single passing mentions (for example Ch 7 "Particulate Nature of Matter"). **Weak.** |
| 9 | Exploration | iesc1 (0-13) | First Edition Apr 2026 (Chaitra 1948) | Anveshan (ihsc1) | Ch 5 "Exploring Mixtures and their Separation", §5.3.1 Crystallization (iesc105.pdf, PDF pp.6–9): evaporation is used as part of separation. **Medium–low.** The older title "Matter in Our Surroundings" is **not** in any currently listed Class 4–10 book. |
| 10 | Science | jesc1 (0-13) | First Ed. Dec 2006; Revised Ed. Oct 2022; latest reprint Jan 2026 | Vigyan (jhsc1) | No matching chapter title in Contents (Ch 1–13). Chapters were not text-scanned. **Not a match.** |

## 3. Recommended mapping

| Topic | Class | Book (code) | Chapter no. | Chapter title | Confidence | Status |
|---|---|---|---|---|---|---|
| fraction_addition_unlike_denominators | 6 | Ganita Prakash (fegp1) | 7 | Fractions | high | verified |
| simple_past_tense (primary) | 4 | Santoor (desa1) | 9 | Hekko | medium | verified |
| simple_past_tense (alternate) | 6 | Poorvi (fepr1) | Unit 2; the text is not numbered | The Unlikely Best Friends | medium | verified |
| evaporation | 6 | Curiosity (fecu1) | 8 | A Journey through States of Water | high | verified |

The English match is medium even though it is verified, because simple past is taught in a single exercise inside a literature chapter. NCERT has no grammar chapter for it.

### Full chapter lists of the recommended books

**Ganita Prakash, Class 6 (fegp1).** Source: Contents in [fegp1ps.pdf](https://ncert.nic.in/textbook/pdf/fegp1ps.pdf).
1. Patterns in Mathematics
2. Lines and Angles
3. Number Play
4. Data Handling and Presentation
5. Prime Time
6. Perimeter and Area
7. Fractions
8. Playing with Constructions
9. Symmetry
10. The Other Side of Zero

**Santoor, Class 4 (desa1).** Source: Contents in [desa1ps.pdf](https://ncert.nic.in/textbook/pdf/desa1ps.pdf).
- Unit 1, My Land:
  1. Together We Can
  2. The Tinkling Bells
  3. Be Smart, Be Safe
- Unit 2, My Beautiful World:
  4. One Thing at a Time
  5. The Old Stag
  6. Braille
- Unit 3, Fun with Games:
  7. Fit Body, Fit Mind, Fit Nation
  8. The Lagori Champions
  9. Hekko
- Unit 4, Up High:
  10. The Swing
  11. A Journey to the Magical Mountains
  12. Maheshwar
- The book also has Self Assessment 1 and 2.

**Poorvi, Class 6 (fepr1), the alternate.** Source: Contents in [fepr1ps.pdf](https://ncert.nic.in/textbook/pdf/fepr1ps.pdf). Units are numbered; the texts inside them are not.
- Unit 1, Fables and Folk Tales: A Bottle of Dew; The Raven and the Fox; Rama to the Rescue
- Unit 2, Friendship: The Unlikely Best Friends; A Friend's Prayer; The Chair
- Unit 3, Nurturing Nature: Neem Baba; What a Bird Thought; Spices that Heal Us
- Unit 4, Sports and Wellness: Change of Heart; The Winner; Yoga—A Way of Life
- Unit 5, Culture and Tradition: Hamara Bharat—Incredible India!; The Kites; Ila Sachani: Embroidering Dreams with her Feet; National War Memorial

**Curiosity, Class 6 (fecu1).** Source: Contents in [fecu1ps.pdf](https://ncert.nic.in/textbook/pdf/fecu1ps.pdf).
1. The Wonderful World of Science
2. Diversity in the Living World
3. Mindful Eating: A Path to a Healthy Body
4. Exploring Magnets
5. Measurement of Length and Motion
6. Materials Around Us
7. Temperature and its Measurement
8. A Journey through States of Water
9. Methods of Separation in Everyday Life
10. Living Creatures: Exploring their Characteristics
11. Nature's Treasures
12. Beyond Earth

## 4. Seed data (YAML)

```yaml
# All facts from ncert.nic.in, accessed 2026-11-27. Metadata only.
textbooks:
  - id: ncert-c6-math-ganita-prakash
    class: 6
    subject: mathematics
    title: "Ganita Prakash"
    medium: en
    edition: "First Edition August 2024; reprinted December 2024 and January 2026; PDF pages footed 'Reprint 2026-27'"
    source_url: "https://ncert.nic.in/textbook/pdf/fegp1ps.pdf"   # listed at https://ncert.nic.in/textbook.php as textbook.php?fegp1=0-10
    verification_status: verified
    verified_at: "2026-11-27"
    chapters:
      - {number: 1, title: "Patterns in Mathematics", source_url: "https://ncert.nic.in/textbook/pdf/fegp101.pdf", verification_status: verified}
      - {number: 2, title: "Lines and Angles", source_url: "https://ncert.nic.in/textbook/pdf/fegp102.pdf", verification_status: verified}
      - {number: 3, title: "Number Play", source_url: "https://ncert.nic.in/textbook/pdf/fegp103.pdf", verification_status: verified}
      - {number: 4, title: "Data Handling and Presentation", source_url: "https://ncert.nic.in/textbook/pdf/fegp104.pdf", verification_status: verified}
      - {number: 5, title: "Prime Time", source_url: "https://ncert.nic.in/textbook/pdf/fegp105.pdf", verification_status: verified}
      - {number: 6, title: "Perimeter and Area", source_url: "https://ncert.nic.in/textbook/pdf/fegp106.pdf", verification_status: verified}
      - {number: 7, title: "Fractions", source_url: "https://ncert.nic.in/textbook/pdf/fegp107.pdf", verification_status: verified}
      - {number: 8, title: "Playing with Constructions", source_url: "https://ncert.nic.in/textbook/pdf/fegp108.pdf", verification_status: verified}
      - {number: 9, title: "Symmetry", source_url: "https://ncert.nic.in/textbook/pdf/fegp109.pdf", verification_status: verified}
      - {number: 10, title: "The Other Side of Zero", source_url: "https://ncert.nic.in/textbook/pdf/fegp110.pdf", verification_status: verified}

  - id: ncert-c4-english-santoor
    class: 4
    subject: english
    title: "Santoor"
    medium: en
    edition: "First Edition March 2025; further imprint dated January 2026; PDF pages footed 'Reprint 2026-27'"
    source_url: "https://ncert.nic.in/textbook/pdf/desa1ps.pdf"   # listed as textbook.php?desa1=0-12
    verification_status: verified
    verified_at: "2026-11-27"
    chapters:
      - {number: 1, title: "Together We Can", source_url: "https://ncert.nic.in/textbook/pdf/desa101.pdf", verification_status: verified}
      - {number: 2, title: "The Tinkling Bells", source_url: "https://ncert.nic.in/textbook/pdf/desa102.pdf", verification_status: verified}
      - {number: 3, title: "Be Smart, Be Safe", source_url: "https://ncert.nic.in/textbook/pdf/desa103.pdf", verification_status: verified}
      - {number: 4, title: "One Thing at a Time", source_url: "https://ncert.nic.in/textbook/pdf/desa104.pdf", verification_status: verified}
      - {number: 5, title: "The Old Stag", source_url: "https://ncert.nic.in/textbook/pdf/desa105.pdf", verification_status: verified}
      - {number: 6, title: "Braille", source_url: "https://ncert.nic.in/textbook/pdf/desa106.pdf", verification_status: verified}
      - {number: 7, title: "Fit Body, Fit Mind, Fit Nation", source_url: "https://ncert.nic.in/textbook/pdf/desa107.pdf", verification_status: verified}
      - {number: 8, title: "The Lagori Champions", source_url: "https://ncert.nic.in/textbook/pdf/desa108.pdf", verification_status: verified}
      - {number: 9, title: "Hekko", source_url: "https://ncert.nic.in/textbook/pdf/desa109.pdf", verification_status: verified}
      - {number: 10, title: "The Swing", source_url: "https://ncert.nic.in/textbook/pdf/desa110.pdf", verification_status: verified}
      - {number: 11, title: "A Journey to the Magical Mountains", source_url: "https://ncert.nic.in/textbook/pdf/desa111.pdf", verification_status: verified}
      - {number: 12, title: "Maheshwar", source_url: "https://ncert.nic.in/textbook/pdf/desa112.pdf", verification_status: verified}

  - id: ncert-c6-english-poorvi
    class: 6
    subject: english
    title: "Poorvi"
    medium: en
    edition: "First Edition June 2024; reprinted March 2025 and January 2026; PDF pages footed 'Reprint 2026-27'"
    source_url: "https://ncert.nic.in/textbook/pdf/fepr1ps.pdf"   # listed as textbook.php?fepr1=0-5 (5 unit PDFs)
    verification_status: verified
    verified_at: "2026-11-27"
    chapters:   # partial: only the text used by the alternate mapping (Unit 2: Friendship). Texts inside units are unnumbered.
      - {number: null, title: "The Unlikely Best Friends", source_url: "https://ncert.nic.in/textbook/pdf/fepr102.pdf", verification_status: verified}

  - id: ncert-c6-science-curiosity
    class: 6
    subject: science
    title: "Curiosity"
    medium: en
    edition: "First Edition July 2024; reprinted December 2024 and January 2026; PDF pages footed 'Reprint 2026-27'"
    source_url: "https://ncert.nic.in/textbook/pdf/fecu1ps.pdf"   # listed as textbook.php?fecu1=0-12
    verification_status: verified
    verified_at: "2026-11-27"
    chapters:
      - {number: 1, title: "The Wonderful World of Science", source_url: "https://ncert.nic.in/textbook/pdf/fecu101.pdf", verification_status: verified}
      - {number: 2, title: "Diversity in the Living World", source_url: "https://ncert.nic.in/textbook/pdf/fecu102.pdf", verification_status: verified}
      - {number: 3, title: "Mindful Eating: A Path to a Healthy Body", source_url: "https://ncert.nic.in/textbook/pdf/fecu103.pdf", verification_status: verified}
      - {number: 4, title: "Exploring Magnets", source_url: "https://ncert.nic.in/textbook/pdf/fecu104.pdf", verification_status: verified}
      - {number: 5, title: "Measurement of Length and Motion", source_url: "https://ncert.nic.in/textbook/pdf/fecu105.pdf", verification_status: verified}
      - {number: 6, title: "Materials Around Us", source_url: "https://ncert.nic.in/textbook/pdf/fecu106.pdf", verification_status: verified}
      - {number: 7, title: "Temperature and its Measurement", source_url: "https://ncert.nic.in/textbook/pdf/fecu107.pdf", verification_status: verified}
      - {number: 8, title: "A Journey through States of Water", source_url: "https://ncert.nic.in/textbook/pdf/fecu108.pdf", verification_status: verified}
      - {number: 9, title: "Methods of Separation in Everyday Life", source_url: "https://ncert.nic.in/textbook/pdf/fecu109.pdf", verification_status: verified}
      - {number: 10, title: "Living Creatures: Exploring their Characteristics", source_url: "https://ncert.nic.in/textbook/pdf/fecu110.pdf", verification_status: verified}
      - {number: 11, title: "Nature's Treasures", source_url: "https://ncert.nic.in/textbook/pdf/fecu111.pdf", verification_status: verified}
      - {number: 12, title: "Beyond Earth", source_url: "https://ncert.nic.in/textbook/pdf/fecu112.pdf", verification_status: verified}

mappings:
  - topic: fraction_addition_unlike_denominators
    textbook_id: ncert-c6-math-ganita-prakash
    chapter_number: 7
    confidence: high
    verification_status: verified
    evidence: "fegp1ps.pdf Contents lists Chapter 7 'Fractions' (p.151). In fegp107.pdf, section heading 7.8 'Addition and Subtraction of Fractions' is on PDF p.25 (book p.175), and a subheading on adding fractions with different fractional units/denominators is on PDF p.27 (book p.177)."
  - topic: simple_past_tense
    textbook_id: ncert-c4-english-santoor
    chapter_number: 9
    confidence: medium
    verification_status: verified
    evidence: "desa1ps.pdf Contents lists '9. Hekko' (p.89). desa109.pdf PDF p.8 (book p.96): exercise D explicitly names the past simple tense and the -ed verb rule. It is an exercise inside a literature chapter, not a grammar chapter."
  - topic: simple_past_tense   # alternate, older-grade option
    textbook_id: ncert-c6-english-poorvi
    chapter_number: null        # Unit 2 (Friendship); the text is unnumbered
    confidence: medium
    verification_status: verified
    evidence: "fepr1ps.pdf Contents: Unit 2 'The Unlikely Best Friends' (p.39). fepr102.pdf PDF p.10 (book p.48): a 'Let us learn' item introduces three forms of past tense, including simple past."
  - topic: evaporation
    textbook_id: ncert-c6-science-curiosity
    chapter_number: 8
    confidence: high
    verification_status: verified
    evidence: "fecu1ps.pdf Contents lists Chapter 8 'A Journey through States of Water' (p.143). In fecu108.pdf, section 8.1 introduces evaporation (PDF p.3, book p.145) and section 8.5 is on making water evaporate faster or slower (PDF p.11, book p.153)."
```

## 5. Unverified items and open questions

1. **Which grade to seed for English.** The most explicit introduction of simple past found is Class 4 *Santoor* Ch 9 "Hekko". It is reinforced in Class 6 *Poorvi* Unit 2 and Class 8 *Poorvi* Unit 4 (simple past, past progressive and past perfect). Class 7 Unit 2 and Class 9 *Kaveri* Ch 1 contrast simple past with past perfect. The choice between Class 4 and Class 6 is a product decision. Every option is an exercise inside a literature chapter. If BoloGuru needs a "chapter about simple past", no NCERT Class 4–10 book has one.
2. **Science grade choice.** Class 6 *Curiosity* Ch 8 is the clear primary. Secondary options are Class 6 Ch 9 (separation), Class 7 *Curiosity* Ch 7 §7.4 "Water Cycle", and Class 9 *Exploration* Ch 5 §5.3.1. The older chapter "Matter in Our Surroundings" is **not** in any current Class 4–10 listing, so do not seed it.
3. **Maths below Class 6.** Class 5 *Math-Mela* Ch 2 "Fractions" does not add fractions with unlike denominators; it only adds unit fractions repeatedly. Classes 4, 7, 8, 9 and 10 do not cover this topic.
4. **Book-page URLs not fetched directly.** `textbook.php?<code>=0-<n>` URLs are cited because the listing's JavaScript generates them. A direct HTTP fetch returned a generic page (§1.4). Verification rests on the listing plus the PDFs.
5. **Hindi-medium titles.** These are the transliterated names in the English-UI listing (for example "Ganita Prakash (Hindi)", "Jigyasa", "Ganit Mela"). The Devanagari titles were not verified: the Hindi listing (`textbook.php?ln=hi`) returned the generic page, and the Hindi prelims were not parsed.
6. **Listing vs PDF title spelling.** The listing says "Our Wonderous World", while the prelims spell it "Our Wondrous World". For Class 5, the listing says "Math-Mela" and the prelims ISBN line says "Maths Mela". Decide which spelling to store; the PDF spelling is probably the canonical one.
7. **Reused book codes.** Some codes now point to new books: `iemh1` is Ganita Manjari, `iesc1` is Exploration, `ihsc1` is Anveshan (the old "Vigyan" entry for it is commented out), and `iebe1` is Kaveri (presumably formerly Beehive; not verified). Store the code together with the title and edition, never the code alone.
8. **Edition fields.** Santoor 4's second imprint date (January 2026) appears without a "Reprinted" label in the extracted text. Class 10 Mathematics' first-edition date was not extracted (blank in the imprint text).
9. **Class 10 books are older.** The Class 10 books are NCF-2005-era (revised edition 2022). The listing on the access date has no NCF-2023 Class 10 books, which may change for 2027-28. Re-check before seeding Class 10.
10. **Not text-scanned.** Class 9 *Ganita Manjari* and Class 10 *Mathematics* / *Science* chapters were judged by Contents titles only. *Words and Expressions 2* units 4 and 9 returned HTTP 404.
11. **Poorvi 7 text attribution.** The simple-past exercise is on PDF p.40 of the Unit 2 PDF. Attributing it to "Say the Right Thing" is inferred from the book page number falling in that text's Contents page range.

## 6. Phase 4 re-check (accessed 2026-11-28)
- `https://ncert.nic.in/textbook/pdf/fepr102.pdf` (Class 6 *Poorvi*, Unit 2): HTTP 200, `application/pdf`, 12,342,631 bytes.
- `https://ncert.nic.in/textbook/pdf/fecu108.pdf` (Class 6 *Curiosity*, Ch 8): HTTP 200, `application/pdf`, 7,233,382 bytes.

Both were checked with curl from the development host. A sandboxed fetcher failed on the site's TLS chain ("unable to get local issuer certificate"); curl succeeded with normal verification. Titles and sections are as recorded in §2b, §2c and §4, verified 2026-11-27. No body text was copied.

**Owner decision (2026-11-28):** English seeds Class 6 *Poorvi*, Unit 2, "The Unlikely Best Friends". This closes open question 1 in §5, and Science uses Class 6 *Curiosity* Ch 8. All three seed subjects are now Class 6.
