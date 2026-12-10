"""Use the provided loop and replay the agent-visible prefix for one continuation."""

from mini_agent.agent import Agent
from mini_agent.policies import Message


class ContinueAttempt(Agent):
    def __init__(self, *, prior_messages, **kwargs):
        super().__init__(**kwargs)
        self.prior_messages = prior_messages

    def prepare_step(self, step):
        if step == 1 and self.prior_messages:
            self.messages[:] = [
                *self.prior_messages,
                Message(
                    role="user",
                    kind="assistant_history",
                    content=(
                        "Continue working on the same bug report in the current repository. "
                        "Reconsider relevant cases, verify the fix, and submit when done."
                    ),
                ),
            ]
