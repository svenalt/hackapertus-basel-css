# Hack Apertus Basel — Challenge Partner: CSS

**No Risk, No Prompt**

Template repository for [Hack Apertus](https://hackapertus.ch/) submissions.
Every project keeps the same layout, so organizers and judges find the same
things in the same place.

Submissions must use the v1.5 Apertus model family.
The submission must comply with the [HackApertus T&C](https://hackapertus.ch/terms-and-conditions) and the [model and challenge requirements](https://hackapertus.notion.site/basel-challenges-model-requirements)

## 🎯 The Challenge

Voicebot for Swiss Health Insurance Customers

The voicebot that helps customers understand the Swiss health insurance system, with sources and clarifying questions.

## 🔧 Resources & Tools

Check our resources & tools page for detailed information:
[Resources & Tools](https://hackapertus.notion.site/basel-resources-tools)

| Models           | URL                                      |
|------------------|------------------------------------------|
| Apertus v1.5 8B  | [huggingface.co/swiss-ai/Apertus-v1.5-8B](https://huggingface.co/swiss-ai/Apertus-v1.5-8B)  |
| Apertus v1.5 70B | [huggingface.co/swiss-ai/Apertus-v1.5-70B](https://huggingface.co/swiss-ai/Apertus-v1.5-70B) |

## The structure

Keep the files and directories as shown below — don't rename or move them.

| Path | What it is |
| --- | --- |
| `README.md` | The submission requirements |
| `technical_report.md` | The deeper write-up: architecture, evaluation, limitations |
| `challenge_description.md` | Complete Challenge description incl. deliverables 
| `LICENSE` | Apache-2.0 |
| `src/` | Your code |

## Environment

- Include instructions for running the project in your technical report.
- Use the following environment variables:
```
LLM_NAME — name and version of the model
LLM_BASE_URL — endpoint base URL
LLM_API_KEY — your API key
```

### Setting up `.env`

The settings live in a git-ignored `.env` at the repo root, read by the backend and by
`docker compose`. `scripts/setup_env.sh` creates it from `.env.example`, or updates an
existing one, by asking only for what matters:

- what answers (`CSS_APP_BACKEND`: `dummy`, `apertus` or `claude`) and its key;
- speech-to-text (`STT_BACKEND`: `local` or `hf`);
- text-to-speech (`TTS_BACKEND`: `hf_endpoint`, `hf_provider` or `hf_space`); `HF_TOKEN`
  is asked once when any of these needs it. `hf_endpoint` also needs `HF_TTS_ENDPOINT_URL`,
  the address of a Qwen3-TTS server you create once in your own Hugging Face account
  (`src/tts/README.md`, "Inference Endpoint"); `hf_provider` and `hf_space` need no such
  server, so without one leave the URL empty and pick one of them;
- the default language of the app (`UI_LANGUAGE`: `de`, `fr`, `it`, `en`, or the device's);
- whether `docker compose` opens the app to other devices on the network (`BIND_ADDRESS`);
- whether the demo users, whose passwords are public, are added (`NO_MOCK_DB`).

It also makes a random `JWT_SECRET` when `.env` has none, so logins survive a restart of
the API. Each choice has to be typed out; for a key or URL, Enter keeps the current one,
and keys are not shown while you type them. It takes no options (`--help` prints what it
does). Every other setting keeps its default from `.env.example`.

## 📦 Submission Requirements & Deliverables

The submission must:
1. follow the template repo and include all prerequisite files and definitions
2. run end-to-end when judges try to run it

### Git repo (URL)
- Create your repo from this template (**Use this template**).
- Keep the layout as it is: don't rename or move its files.
- Set the repo to PUBLIC (Settings --> Collaborators --> Manage Visibility)
- Submit the URL of YOUR Git repo.

### Technical Report (pdf)
- Update [technical_report.md](technical_report.md) in this repository with all the details for your submission.
- Upload a pdf of your technical report to the root of the repo, named as `TeamName_Report.pdf`.
- Format: pdf, max. 6 pages w/o references
- Submit the pdf of the technical report.

### Demo video (URL)
- Max. 2 min demo video of your prototype
- Add the link to the **Demo** field at the top of [technical_report.md](technical_report.md)
- Submit the URL of the video.

### Pitch deck (pdf)
- Max. 10 slides

## Getting started

1. Click **Use this template** to create your own repository.

## License

All Hack Apertus projects are open-sourced. Please check our Terms & Conditions for specific licensing details (6. What you build is open source): https://hackapertus.ch/terms-and-conditions

This project: code under Apache-2.0 (`LICENSE`), documentation under CC-BY-4.0, and the
data the team made (knowledge base, test cases, mock data) under CDLA-Permissive-2.0.
Details in [technical_report.md](technical_report.md#license).

## Support

### FAQ
💡 https://hackapertus.ch/faq

### Contact

💬 In case you have questions, join the conversation on Discord. Alternatively, send an email to “hello@hackapertus.ch”.
