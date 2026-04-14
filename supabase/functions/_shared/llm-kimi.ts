import type { LLMAdapter } from './llm-adapter.ts';

export class KimiAdapter implements LLMAdapter {
  maxContextWindow = 128000;
  private apiKey: string;

  constructor(apiKey: string) {
    this.apiKey = apiKey;
  }

  estimateTokens(text: string): number {
    return Math.ceil(text.length * 1.5);
  }

  async sendMessage(systemPrompt: string, userContent: string): Promise<string> {
    const res = await fetch('https://api.moonshot.cn/v1/chat/completions', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${this.apiKey}`,
      },
      body: JSON.stringify({
        model: 'moonshot-v1-128k',
        messages: [
          { role: 'system', content: systemPrompt },
          { role: 'user', content: userContent },
        ],
        temperature: 0.3,
      }),
    });

    if (!res.ok) {
      const err = await res.text();
      throw new Error(`Kimi API error ${res.status}: ${err}`);
    }

    const data = await res.json();
    return data.choices[0].message.content;
  }
}
