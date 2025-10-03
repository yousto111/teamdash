import http.client
import json

conn = http.client.HTTPSConnection("api.infobip.com")
payload = json.dumps({
    "messages": [
        {
            "destinations": [{"to":"212648402738"}],
            "from": "38515507799",
            "language": "en",
            "text": "Welcome to Infobip! This is a sample voice message made with the text-to-speech feature. You can write any text and send it as an audio message to your clients and customers.",
            "voice": {
                "name": "Joanna",
                "gender": "female"
            }
        }
    ]
})
headers = {
    'Authorization': 'App 8a787af04e755673312a36cf3d3c037e-2f7c4567-0a4b-4ac9-be65-7c8e5f5e2cd9',
    'Content-Type': 'application/json',
    'Accept': 'application/json'
}
conn.request("POST", "/tts/3/advanced", payload, headers)
res = conn.getresponse()
data = res.read()
print(data.decode("utf-8"))