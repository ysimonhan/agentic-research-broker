const apiKey = data.auth.apiKey;
const content = data.input.content;
const preset = data.input.presetSelection;
const includeSnippets = data.input.includeSnippets;

if (!content || content.trim() === "") {
  throw new Error("No content provided.");
}

if (!preset || preset.trim() === "") {
  throw new Error("No preset selected.");
}

const overwritePresetModel = {
  "fast-search": "nvidia/nemotron-3-super-120b-a12b",
  "pro-search": "openai/gpt-5.5",
};

const model = overwritePresetModel[preset];
if (!model) {
  throw new Error(`Unknown preset: ${preset}. Use fast-search or pro-search.`);
}

const response = await ld.request({
  method: "POST",
  url: "https://api.perplexity.ai/v1/agent",
  headers: {
    "Authorization": `Bearer ${apiKey}`,
    "Content-Type": "application/json",
    "Accept": "application/json"
  },
  body: {
    preset: preset,
    model: model,
    input: content.trim()
  }
});

if (response.status !== 200) {
  // Safely extract error details without causing undefined
  const errorBody = response.json || response.text || "No body returned";
  throw new Error(
    `Perplexity request failed. Status: ${response.status} — ${JSON.stringify(errorBody)}`
  );
}

const result = response.json;

let answerText = "";
const webSources = [];
const pageSources = [];
let pageIndex = 1;

for (const item of result.output || []) {
  if (item.type === "search_results" && item.results) {
    for (const sr of item.results) {
      webSources.push({
        ref: `web:${sr.id}`,
        title: sr.title,
        url: sr.url,
        snippet: sr.snippet || ""
      });
    }
  }

  if (item.type === "fetch_url_results" && item.contents) {
    for (const fc of item.contents) {
      pageSources.push({
        ref: `page:${pageIndex}`,
        title: fc.title,
        url: fc.url,
        snippet: fc.snippet || ""
      });
      pageIndex++;
    }
  }

  if (item.type === "message" && item.content) {
    for (const part of item.content) {
      if (part.type === "output_text" && part.text) {
        answerText += part.text;
      }
    }
  }
}

if (!answerText) {
  throw new Error("No answer text returned from Perplexity.");
}

const showSnippets = includeSnippets === true || includeSnippets === "true";

const allSources = [...webSources, ...pageSources];

const sourcesFormatted = allSources.map(s => {
  const entry = {
    ref: s.ref,
    title: s.title,
    url: s.url
  };
  if (showSnippets && s.snippet) {
    entry.snippet = s.snippet;
  }
  return entry;
});

return {
  answer: answerText,
  sources: sourcesFormatted,
  model: result.model || model,
  tokens: result.usage?.total_tokens || null,
  cost: result.usage?.cost?.total_cost != null
    ? `$${result.usage.cost.total_cost.toFixed(4)}`
    : null
};
