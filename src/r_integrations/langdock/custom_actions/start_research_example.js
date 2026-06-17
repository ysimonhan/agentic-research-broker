const apiKey = data.auth.apiKey;
const brokerUrl = data.input.brokerUrl;
const content = data.input.content;
const preset = data.input.presetSelection || "deep-research";
const model = data.input.modelSelection;

if (!brokerUrl || brokerUrl.trim() === "") {
  throw new Error("No broker URL configured.");
}

if (!content || content.trim() === "") {
  throw new Error("No research prompt provided.");
}

const response = await ld.request({
  method: "POST",
  url: brokerUrl.replace(/\/$/, "") + "/research",
  headers: {
    "Authorization": "Bearer " + apiKey,
    "Content-Type": "application/json",
  },
  body: {
    prompt: content.trim(),
    preset: preset,
    model: model && model.trim() !== "" ? model.trim() : null,
  },
});

if (response.status !== 200) {
  const errorBody = response.json || response.text || "No body returned";
  throw new Error("Broker error. Status: " + response.status + " - " + JSON.stringify(errorBody));
}

return response.json;
