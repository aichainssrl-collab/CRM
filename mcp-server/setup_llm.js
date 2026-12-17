db.app_settings.updateOne(
  { _id: "llm" },
  {
    $set: {
      provider: "custom",
      model: "xiaomi-token-plan-ams/mimo-v2.6-pro",
      baseUrl: "http://host.docker.internal:56854/v1",
      apiKey: "Wdk2Eqe6RFGHtmg6y3r49NJgCF81soQi7s7J-oncM30",
      updatedAt: new Date()
    }
  },
  { upsert: true }
)
