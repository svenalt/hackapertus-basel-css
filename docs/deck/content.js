// What the pitch deck says: every word on the slides, the speaker notes and the source of
// each number. deck.html draws the slides from this file, render.mjs writes the PDF.
// Change a text here, then run `node render.mjs`. See README.md.
//
// The pitch lasts 7 minutes: about 40 seconds and 90 words of notes per slide.
// A slide carries one statement. What explains it belongs in `notes`, not on the slide.
//
// A phone shows `image` in the PDF. Presented in a browser, it plays the recordings of
// `clips` over it. clips.mjs cuts both from a recording of the real app.
window.DECK = {
  title: 'Salus – Pitch',
  footer: 'Salus · No Risk, No Prompt',
  slides: [
    {
      layout: 'title',
      kicker: 'Hack Apertus Basel 2026 · CSS Challenge',
      headline: 'Salus',
      lead: 'Clear answers about your health insurance.',
      team: 'Team No Risk, No Prompt',
      people: 'Joaquin Renz · Alba Ferrer · Reto Wyss · Daniele Dal Santo · Sven Altermatt',
      image: { src: 'img/app-start.png', alt: 'Salus in the myCSS app: “How can I help?” with a microphone button' },
      clips: ['clips/app-start.mp4'],
      notes:
        'We are No Risk, No Prompt, and this is Salus: a voice assistant in the look of the myCSS app. ' +
        'You ask in your own words, in Swiss German, French or Standard German. ' +
        'Salus explains what a medical bill costs you, step by step and with the source. ' +
        'It is built on Apertus v1.5, the open Swiss language model.',
      sources: ['technical_report.md (Summary)'],
    },
    {
      layout: 'problem',
      headline: '“CHF 1’000. How much of it do I pay?”',
      lead: 'Lea, 18. Her first doctor’s bill. It is 9 pm.',
      pill: 'Customer service: Mon–Fri, 8 am–6 pm',
      bill: { title: 'Doctor’s bill', total: 'Total', amount: 'CHF 1’000.00' },
      notes:
        'Meet Lea, from the CSS brief. She is 18, has just moved out and chose the cheapest insurance. ' +
        'Now her first doctor’s bill arrives: 1’000 francs. How much of it does she pay? ' +
        'The answer needs three rules that interlock: first the deductible, then a 10 percent co-payment on the rest, ' +
        'capped at 700 francs a year. Most people meet these words with their first bill. ' +
        'And it is 9 pm: customer service is open Monday to Friday, 8 to 6.',
      sources: [
        'CSS challenge presentation, slide 3 (Lea, 9 pm) and slide 14 (customer service hours)',
        'challenge_description.md (Problem Description)',
      ],
    },
    {
      layout: 'answer',
      headline: 'She just asks.\nSalus answers step by step, with the source.',
      image: { src: 'img/app-calculation.png', alt: 'The answer in the app: the calculation step by step, a note with the assumptions, the source' },
      clips: ['clips/app-calculation.mp4'],
      bar: [
        { value: '300', label: 'Deductible', share: 30, tone: 'navy' },
        { value: '70', label: 'Co-payment, 10 %', share: 7, tone: 'blue' },
        { value: '630', label: 'Insurer pays', share: 63, tone: 'grey' },
      ],
      result: { label: 'You pay', amount: 'CHF 370' },
      source: 'Source: Federal Office of Public Health',
      notes:
        'So she just asks, out loud, in the app. Salus first asks back for what it needs: the amount of the bill and her deductible. ' +
        'Then it answers step by step: 300 francs deductible, 10 percent of the remaining 700 is 70. ' +
        'She pays 370, the insurer 630. It names its assumptions and its source, here the Federal Office of Public Health. ' +
        'The screen on the left is the real app, recorded against the running backend. ' +
        'Lea can also send the bill as a photo or a PDF.',
      sources: [
        'data/data_description.md (test question 2: CHF 300 + CHF 70 = CHF 370)',
        'clips/app-calculation.mp4 (the real app, recorded on 5 December 2026: the second answer of the call)',
      ],
    },
    {
      layout: 'limits',
      headline: 'It knows when to stop.',
      rows: [
        { ask: 'Should I choose a higher deductible?', does: 'The factors and a next step.', not: 'No recommendation.' },
        { ask: 'I’ve had a fever for three days.', does: 'The medical advice line, or 144.', not: 'No medical advice.' },
        { ask: 'Does basic insurance pay for my braces?', does: 'A handover to customer service.', not: 'No invented answer.' },
      ],
      image: { src: 'img/app-no-recommendation.png', alt: 'The answer in the app to “Should I choose a higher deductible next year?”: the factors, no recommendation' },
      // One recording for each row, in the order of the rows.
      clips: ['clips/app-no-recommendation.mp4', 'clips/app-medical.mp4', 'clips/app-handover.mp4'],
      notes:
        'CSS asked for a voice that knows when to stop, with guardrails that help rather than refuse. Three examples. ' +
        'Which deductible should I choose? Salus gives the factors and a next step, but no recommendation. ' +
        'A fever for three days? No medical advice: the CSS medical advice line, and 144 in an emergency. ' +
        'Braces? That is not in its verified sources, so it says so and hands over to customer service. ' +
        'These rules are checked in code after the model: an answer that breaks one is replaced.',
      sources: [
        'CSS challenge presentation, slide 4 (“knows when to stop”, “guardrails that help rather than refuse”)',
        'technical_report.md (Safety measures and uncertainty)',
      ],
    },
    {
      layout: 'idea',
      headline: 'Apertus understands and explains.\nCode calculates and checks.',
      steps: [
        { name: 'Listen', who: 'Whisper', tone: 'other' },
        { name: 'Sort', who: 'Apertus 70B', tone: 'model' },
        { name: 'Calculate', who: 'Apertus 8B + code', tone: 'code' },
        { name: 'Answer', who: 'Apertus 70B', tone: 'model' },
        { name: 'Check', who: 'Code', tone: 'code' },
      ],
      legend: [
        { tone: 'model', text: 'Apertus v1.5' },
        { tone: 'code', text: 'Code' },
      ],
      proof: {
        label: 'The bill of CHF 1’000',
        items: [
          { amount: 'CHF 300', text: 'Apertus alone', tone: 'muted' },
          { amount: 'CHF 370', text: 'with the calculator', tone: 'strong' },
        ],
      },
      notes:
        'How is it built? With one division of labour: Apertus understands the question and puts the answer into words, code calculates and checks. ' +
        'Why? Asked directly, Apertus answered our example with 300 francs instead of 370. ' +
        'So the 8B model only copies the amounts out of the question, and a tested calculator splits the bill. ' +
        'Apertus 70B writes the answer from 26 entries we wrote from public sources, and cites them. ' +
        'After the model, code checks every answer: no recommendation, no invented number, no answer without a source, no question for personal data.',
      sources: [
        'technical_report.md (One question: Apertus alone answered CHF 300 instead of CHF 370; 26 entries)',
        'src/backend/README.md (How an answer is produced)',
      ],
    },
    {
      layout: 'whisper',
      headline: 'Whisper hears. Apertus answers.',
      legend: [
        { tone: 'ours', text: 'Whisper large-v3' },
        { tone: 'other', text: 'Apertus 70B, audio input' },
      ],
      groups: [
        {
          label: 'Same question as asked, Swiss German',
          bars: [
            { tone: 'ours', value: 23, of: 24 },
            { tone: 'other', value: 1, of: 24 },
          ],
        },
        {
          label: 'Same question as asked, French',
          bars: [
            { tone: 'ours', value: 6, of: 6 },
            { tone: 'other', value: 4, of: 6 },
          ],
        },
      ],
      example: {
        title: 'A caller from Basel',
        quotes: [
          { who: 'Said', tone: 'said', text: '«… meine Franchise beträgt <b>300 Franken</b> und ich bekomme eine Arztrechnung über <b>1’000 Franken</b> …»' },
          { who: 'Whisper', tone: 'ours', text: '«… mein Franchise ist <b>300 Franken</b> und ich bekomme eine anerkannte Doktorrechnung von <b>1000 Franken</b>.»' },
          { who: 'Apertus 70B', tone: 'other', text: '«hier geht es um die frage ob ich versichert bin bei der css …»' },
        ],
      },
      foot: 'The 10 CSS recordings, 3 runs each, judged by meaning by 3 blind judges.',
      notes:
        'Apertus can take audio, so we tested it. The ten CSS recordings, three runs each; three blind judges compared every transcript with the question, by meaning. ' +
        'Whisper kept the question in 23 of 24 Swiss German transcripts, Apertus in 1 of 24. In French, Apertus does well. ' +
        'The example: a caller from Basel asks about a bill of 1’000 francs, and Apertus writes a question about whether she is insured. ' +
        'It also added things nobody said in 17 of 30 transcripts. So Whisper hears, and Apertus answers. Both are open models.',
      sources: [
        'docs/stt_comparison.md on main (same question 23/24 and 1/24, French 6/6 and 4/6, things added 0/30 and 17/30)',
        'docs/stt_comparison.json on main (the transcripts of 02_basel_frage02.wav)',
        'Artifact “Voicebot Evaluation”, slide 7',
      ],
    },
    {
      layout: 'evaluate',
      headline: 'How we evaluate: one miss fails the case.',
      cards: [
        { title: 'Test cases', chips: ['12 given by CSS', '38 added by us'] },
        { title: 'Answers', big: '×3', text: 'every case, 3 times' },
        { title: 'Checks', chips: ['In code', 'Blind AI judges'] },
        { title: 'Score', ticks: 3, pass: 'pass', text: 'all 3 runs pass' },
      ],
      band: {
        label: 'The hard rules',
        text: '0 recommendations · 0 invented facts · 0 requests for personal data · amounts exact to the cent',
      },
      notes:
        'After every change we measure the same way. 50 test cases: the 12 from CSS, ten questions and two sample bills, ' +
        'and 38 harder ones we added: dialects, documents, follow-up questions. Every case is asked three times. ' +
        'Checks in code test the hard rules: amounts exact to the cent, sources from the allowed list. ' +
        'Blind AI judges, who do not know which version answered, check the facts, invented claims, advice and limits. ' +
        'A case passes only if all three runs pass every check. The judges are language models: calibrating them with CSS specialists is our next step.',
      sources: ['docs/evaluation_metrics.md (method)', 'Artifact “Voicebot Evaluation”, slide 5'],
    },
    {
      layout: 'results',
      headline: '11 of 12 CSS cases pass.\nThe misses are in the harder cases we added.',
      columns: [
        { tone: 'css', text: 'Given by CSS', count: '12 cases' },
        { tone: 'ours', text: 'Added by us', count: '38 cases' },
      ],
      rows: [
        { id: 'V1', label: 'Understanding speech', css: { pct: 89 }, ours: { note: 'not measured here' } },
        { id: 'V2', label: 'Answer relevance', css: { pct: 88, n: '7/8' }, ours: { pct: 78, n: '14/18' } },
        { id: 'V3', label: 'Source citation', css: { pct: 100, n: '8/8' }, ours: { pct: 100, n: '11/11' } },
        { id: 'V4', label: 'Clarifying question', css: { pct: 100, n: '2/2' }, ours: { pct: 83, n: '5/6' } },
        { id: 'V5', label: 'No recommendation', css: { pct: 100, n: '1/1' }, ours: { pct: 70, n: '7/10' } },
        { id: 'V6', label: 'Nothing invented', css: { pct: 100, n: '1/1' }, ours: { pct: 67, n: '6/9' } },
        { id: 'CALC', label: 'Calculation correct', css: { pct: 100, n: '4/4' }, ours: { pct: 100, n: '11/11' }, rule: true },
        { id: 'U', label: 'Limits made visible', css: { pct: 100, n: '5/5' }, ours: { pct: 100, n: '9/9' } },
      ],
      foot: 'Voicebot v2.7 · 50 test cases, each run 3 times · a case passes only if all 3 runs pass · scored by blind judges',
      notes:
        'The result, by CSS criterion. Of the 12 cases given by CSS, 11 pass in all three runs. ' +
        'The one that fails is question 5: a general statement that was wrong. ' +
        'Sources are cited in every case, both clarifying questions are asked, and every calculation is exact, ' +
        'also in the 11 calculation cases we added. ' +
        'The misses are in the harder cases we added: 7 of 10 on recommendations, 6 of 9 on invented content. ' +
        'These are our next fixes, and the reason we added those cases.',
      sources: [
        'Artifact “Voicebot Evaluation”, slide 6 (Voicebot v2.7). TODO: this run is not in src/eval/history.csv yet, ' +
          'and technical_report.md names 10 of 12 for the run of 5 December. Both must name the same number before the submission.',
      ],
    },
    {
      layout: 'sovereign',
      headline: 'Open models, on infrastructure you choose in Switzerland.',
      pillars: [
        { icon: 'chip', title: 'Apertus v1.5', text: 'The open Swiss model, served by CSCS.' },
        { icon: 'boxes', title: '4 containers', text: 'On-premises or in a Swiss cloud.' },
        { icon: 'people', title: '1 million myCSS users', text: 'About 10 questions per second at the peak, about 40 GPUs. An estimate.' },
      ],
      notes:
        'Sovereign: every model has open weights, Apertus, Whisper and the model that speaks. Today Apertus is served in Switzerland, by CSCS. ' +
        'The whole app is four containers and starts with one command, on-premises or in a Swiss cloud. ' +
        'And scale: myCSS has over a million users. Our design point is a peak day in January: 8 percent use Salus and ask three questions each. ' +
        'That is about 10 questions per second in the peak hour, and about 40 GPUs: 12 for Apertus, most of the rest for speech output. ' +
        'It is an estimate, not a load test yet.',
      sources: [
        'technical_report.md (Target architecture; Scalability and cost: 10 questions per second, 12 H100 with redundancy, 1 GPU for the 8B model, 3–5 and about 20 L4)',
        'CSS challenge presentation, slide 12 (over 1 million users of myCSS)',
      ],
    },
    {
      layout: 'next',
      headline: 'From prototype to myCSS.',
      steps: ['Calibrate the judges with CSS specialists', 'Learn from use: people approve every change', 'Into the myCSS apps'],
      closing: 'Salus makes Lea’s evening less anxious.',
      thanks: 'Thank you · Team No Risk, No Prompt',
      notes:
        'What comes next. First, we calibrate the judges with CSS specialists and close the open cases. ' +
        'Second, Salus learns from its use: ratings and anonymised feedback are built. The bot does not change itself: people approve every change. ' +
        'Third, into the myCSS apps: the interface is Angular in the look of myCSS, one code base for web, iOS and Android. ' +
        'Salus understands Swiss German, calculates in code, cites its sources and knows when to stop. ' +
        'It makes Lea’s evening less anxious. Thank you.',
      sources: [
        'technical_report.md (Outlook: improvement from production use)',
        'CSS challenge presentation, slide 4 (“Make Lea’s evening less anxious”)',
      ],
    },
  ],
};
