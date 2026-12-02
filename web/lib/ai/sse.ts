/** One server-sent event: its name and its data, parsed as JSON. */
export type ServerSentEvent = { event: string; data: unknown }

/**
 * Reads a text/event-stream body event by event (events end with a blank line; comment lines,
 * starting with ":", are ignored). Stops when the stream ends or the request is aborted.
 */
export async function* readServerSentEvents(
  body: ReadableStream<Uint8Array>
): AsyncGenerator<ServerSentEvent> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ""
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) {
        break
      }
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n?/g, "\n")
      let end = buffer.indexOf("\n\n")
      while (end !== -1) {
        const event = parse(buffer.slice(0, end))
        buffer = buffer.slice(end + 2)
        if (event) {
          yield event
        }
        end = buffer.indexOf("\n\n")
      }
    }
  } finally {
    reader.releaseLock()
  }
}

function parse(block: string): ServerSentEvent | null {
  let event = "message"
  const data: string[] = []
  for (const line of block.split("\n")) {
    if (line.startsWith(":")) {
      continue
    }
    const colon = line.indexOf(":")
    const field = colon === -1 ? line : line.slice(0, colon)
    const value = colon === -1 ? "" : line.slice(colon + 1).replace(/^ /, "")
    if (field === "event") {
      event = value
    } else if (field === "data") {
      data.push(value)
    }
  }
  if (data.length === 0) {
    return null
  }
  return { event, data: JSON.parse(data.join("\n")) }
}
