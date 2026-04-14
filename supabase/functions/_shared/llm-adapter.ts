import { KimiAdapter } from './llm-kimi.ts';
import { ClaudeAdapter } from './llm-claude.ts';
import { GeminiAdapter } from './llm-gemini.ts';

export interface LLMAdapter {
  sendMessage(systemPrompt: string, userContent: string): Promise<string>;
  estimateTokens(text: string): number;
  maxContextWindow: number;
}

export function getAdapter(provider: string): LLMAdapter {
  switch (provider) {
    case 'kimi':
      return new KimiAdapter(Deno.env.get('MOONSHOT_API_KEY')!);
    case 'claude':
      return new ClaudeAdapter(Deno.env.get('ANTHROPIC_API_KEY')!);
    case 'gemini':
      return new GeminiAdapter(Deno.env.get('GOOGLE_AI_API_KEY')!);
    default:
      throw new Error(`Unknown provider: ${provider}`);
  }
}
