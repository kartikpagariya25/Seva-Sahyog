from django.core.mail.backends.base import BaseEmailBackend


class EmailBackend(BaseEmailBackend):
    def send_messages(self, messages):
        for message in messages:
            print(f"\n\033[1;33m✉  {message.subject}\033[0m\n   To: {', '.join(message.to)}\n\n{message.body}\n", flush=True)
        return len(messages)
