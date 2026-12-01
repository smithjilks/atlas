import { expect } from "@playwright/test"

const MAILPIT_URL = process.env.MAILPIT_URL ?? "http://localhost:8025"

type Summary = { ID: string; Created: string }

/** Waits for the newest email to an address and returns the invitation link in it. */
export async function invitationLink(
  to: string,
  { after }: { after?: string } = {}
) {
  let link: string | undefined
  await expect
    .poll(
      async () => {
        const query = encodeURIComponent(`to:"${to}"`)
        const search = await fetch(
          `${MAILPIT_URL}/api/v1/search?query=${query}`
        )
        const { messages } = (await search.json()) as { messages: Summary[] }
        const newest = messages.find((message) => message.ID !== after)
        if (!newest) {
          return undefined
        }
        const message = (await (
          await fetch(`${MAILPIT_URL}/api/v1/message/${newest.ID}`)
        ).json()) as {
          Text: string
        }
        link = message.Text.match(/https?:\/\/\S+\/invite\?token=[\w-]+/)?.[0]
        return link && { id: newest.ID, link }
      },
      { message: `an invitation email to ${to}`, timeout: 15_000 }
    )
    .toBeTruthy()
  return link!
}

/** The id of the newest email to an address, to tell a later email from it. */
export async function newestEmailId(to: string) {
  const search = await fetch(
    `${MAILPIT_URL}/api/v1/search?query=${encodeURIComponent(`to:"${to}"`)}`
  )
  const { messages } = (await search.json()) as { messages: Summary[] }
  return messages[0]?.ID
}
