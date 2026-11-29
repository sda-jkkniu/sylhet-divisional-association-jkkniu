/**Public contact API call (Phase 16 Step 1).

Wraps ``POST /api/v1/public/contact`` — no login needed.
*/

import { apiFetch } from "./client";

export interface ContactFormValues {
  name: string;
  email: string;
  subject: string;
  message: string;
}

export interface ContactResponse {
  received: boolean;
  id: string;
}

export function submitContact(
  values: ContactFormValues,
): Promise<ContactResponse> {
  return apiFetch<ContactResponse>("/api/v1/public/contact", {
    method: "POST",
    body: JSON.stringify(values),
  });
}
