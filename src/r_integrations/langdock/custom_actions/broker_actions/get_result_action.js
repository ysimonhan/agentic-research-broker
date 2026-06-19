const apiKey = data.auth.apiKey;
const jobId = data.input.jobId;

if (!jobId || jobId.trim() === "") {
  throw new Error("No job ID provided.");
}

const response = await ld.request({
  method: "GET",
  url: "BROKER_URL_VALUE/research/" + jobId.trim(),
  headers: {
    "Authorization": "Bearer " + apiKey,
  },
});

if (response.status !== 200) {
  const errorBody = response.json || response.text || "No body returned";
  throw new Error("Broker error. Status: " + response.status + " - " + JSON.stringify(errorBody));
}

return response.json;
