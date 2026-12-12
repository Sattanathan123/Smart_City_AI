/**
 * Client-side Translation Helper
 * Note: Private Gemini API keys must NOT be exposed in browser VITE_* variables.
 * Client translation safely defers to the local i18n dictionary / token fallback
 * until a server-side translation endpoint is configured.
 */

export async function translateWithGemini(
  text: string,
  targetLang: "ta" | "hi" | "en",
): Promise<string> {
  if (!text || text.trim() === "" || targetLang === "en") return text;
  return text;
}

/**
 * Citizen Complaint Language Pre-Processor
 * Detects if a citizen grievance contains Tamil script and preserves original text
 * for backend/officer processing without exposing private AI keys in the browser.
 */
export async function processCitizenComplaintTranslation(
  description: string
): Promise<{ isTamil: boolean; finalDescription: string; englishTranslation: string }> {
  if (!description || description.trim() === "") {
    return { isTamil: false, finalDescription: description, englishTranslation: description };
  }

  const containsTamil = /[\u0B80-\u0BFF]/.test(description);

  return {
    isTamil: containsTamil,
    finalDescription: description,
    englishTranslation: description,
  };
}
