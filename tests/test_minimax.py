from openai import OpenAI
OPENAI_BASE_URL="https://api.minimaxi.com/v1"
OPENAI_API_KEY="sk-api-A9z87eplw21RCr-zR1muKOJInCp_-dF5lMDvnQkGBYxGoZlornHGSc3lOMfvO_uKKbH6qFqsVj_4ei1JqhvaVa7k8xsRCttF24ir4kL66z07emDBI2c0hog"
client = OpenAI(
    api_key="sk-api-A9z87eplw21RCr-zR1muKOJInCp_-dF5lMDvnQkGBYxGoZlornHGSc3lOMfvO_uKKbH6qFqsVj_4ei1JqhvaVa7k8xsRCttF24ir4kL66z07emDBI2c0hog",
    base_url="https://api.minimaxi.com/v1",
)

resp = client.chat.completions.create(
    model="MiniMax-M2",
    messages=[
        {"role": "user", "content": "只回复：MiniMax chat ok"}
    ],
    temperature=1.0,
)

print(resp.choices[0].message.content)