/** A fake JWT whose payload says it expires at `exp` (seconds since 1970). Not signed. */
export function fakeJwt(exp: number): string {
  const part = (o: object) =>
    btoa(JSON.stringify(o)).replace(/=+$/, '').replace(/\+/g, '-').replace(/\//g, '_')
  return `${part({ alg: 'HS256' })}.${part({ exp, token_type: 'access' })}.signature`
}
