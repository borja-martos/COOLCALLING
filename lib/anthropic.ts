import Anthropic from '@anthropic-ai/sdk'

export const anthropic = new Anthropic({
  apiKey: process.env.ANTHROPIC_API_KEY!,
})

// ── BRIEF GENERATION ─────────────────────────────────────────
export async function generateBrief(company: string, website: string) {
  const message = await anthropic.messages.create({
    model: 'claude-opus-4-5',
    max_tokens: 512,
    system: `Eres un asistente de ventas experto. Analizas empresas y preparas briefs de 4 bullets para SDRs que van a hacer cold calling. Respondes SIEMPRE en español y SOLO con JSON válido, sin texto adicional.`,
    messages: [
      {
        role: 'user',
        content: `Prepara un brief de llamada para esta empresa.

Empresa: ${company}
Web: ${website || 'no disponible'}

Devuelve EXACTAMENTE este JSON (sin markdown, sin explicaciones):
{
  "insight": "Insight clave sobre la empresa en 1-2 frases máximo",
  "pain": "Dolor probable que podemos resolver, concreto y accionable",
  "hook": "Pregunta de apertura para la llamada, máx 1 frase natural",
  "objection": "Objeción más probable + respuesta corta separados por →"
}`,
      },
    ],
  })

  const text = message.content[0].type === 'text' ? message.content[0].text : ''
  try {
    return JSON.parse(text.trim())
  } catch {
    return {
      insight: `Empresa: ${company}`,
      pain: 'Posible necesidad de optimizar su proceso comercial',
      hook: `¿Cómo gestionáis actualmente la prospección en ${company}?`,
      objection: 'Ya tenemos herramienta → ¿Cómo la complementáis con seguimiento automático?',
    }
  }
}

// ── EMAIL GENERATION ─────────────────────────────────────────
export async function generateEmail(
  company: string,
  result: string,
  notes: string,
  essence?: string,
  brief?: { insight?: string; pain?: string; hook?: string; objection?: string } | null,
  website?: string
) {
  const resultLabels: Record<string, string> = {
    interested: 'interesado en conocer más',
    followup: 'quedamos en hablar de nuevo',
    no_answer: 'no contestó',
    not_interested: 'no interesado',
  }

  const essenceBlock = essence?.trim()
    ? `\n--- QUIÉN ENVÍA EL EMAIL ---\n${essence.trim()}\n`
    : ''

  const briefBlock = brief
    ? `\n--- LO QUE SABEMOS DE ${company.toUpperCase()} ---\nWeb: ${website || 'desconocida'}\nInsight: ${brief.insight || ''}\nDolor principal: ${brief.pain || ''}\nObjeción probable: ${brief.objection || ''}\n`
    : website ? `\nWeb de la empresa: ${website}\n` : ''

  const notesBlock = notes?.trim()
    ? `\n--- NOTAS DE LA LLAMADA ---\n${notes.trim()}\n`
    : '\n--- NOTAS DE LA LLAMADA ---\nSin notas.\n'

  const message = await anthropic.messages.create({
    model: 'claude-opus-4-5',
    max_tokens: 600,
    system: `Eres un experto en ventas B2B. Escribes emails de seguimiento cortos, directos y personalizados en español. Suenan humanos, no de plantilla. Respondes SOLO con JSON válido, sin texto adicional.`,
    messages: [
      {
        role: 'user',
        content: `Escribe un email de seguimiento listo para enviar. El resultado de la llamada fue: ${resultLabels[result] || result}.
${essenceBlock}${briefBlock}${notesBlock}
Instrucciones:
- Cuerpo máximo 120 palabras
- Tono natural y cercano, como si lo escribiera una persona real
- Usa los datos del lead para personalizar (su dolor, su web, lo que se habló)
- Usa la información de quien envía para contextualizar la propuesta de valor
- Termina con un siguiente paso concreto (llamada, demo, respuesta)
- NO uses frases genéricas como "espero que estés bien" o "me pongo en contacto"

Devuelve EXACTAMENTE este JSON:
{
  "subject": "Asunto del email (corto, directo, personalizado)",
  "body": "Cuerpo del email listo para copiar y pegar"
}`,
      },
    ],
  })

  const text = message.content[0].type === 'text' ? message.content[0].text : ''
  try {
    return JSON.parse(text.trim())
  } catch {
    return {
      subject: `Seguimiento — ${company}`,
      body: `Hola,\n\nGracias por el rato de hoy. Quedo pendiente de vuestros próximos pasos.\n\nUn saludo`,
    }
  }
}
