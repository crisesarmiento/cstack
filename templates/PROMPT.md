# Prompt template

Sections to include in every implementation prompt written for a coding agent.

## Delegation

Do not tell the agent to use subagents by default. Split the work only when the parts are independent; if you split, name each part, why it is independent, and how the results are merged, so the owner approves the split together with the prompt. If several symptoms may share one cause, diagnose first and keep it in one agent.
