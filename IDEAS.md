# Ideas for later

Not developed yet.

- **Hand over when the user seems frustrated.** If the conversation shows frustration
  (repeated questions, irritated wording, tone of voice), the assistant offers to book an
  appointment or to call a human, e.g. the customer service center.
- **Build the container images in CI.** A workflow (GitHub Actions, or GitLab CI on a
  GitLab mirror) that builds the `api`, `stt` and `frontend` images from their folders on
  every push and publishes them to a container registry (ghcr.io or the GitLab registry),
  tagged with the commit SHA and `latest` on main.
- Enhance the examples with generation?
- Add in the front end the links to the pages that were used to answer