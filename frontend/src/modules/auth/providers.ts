export const oauthProviders = {
  google: { label: 'Google', csrfHeader: 'X-Google-CSRF', errorKey: 'google_error' },
  facebook: { label: 'Facebook', csrfHeader: 'X-Facebook-CSRF', errorKey: 'facebook_error' },
  '42': { label: '42 Intra', csrfHeader: 'X-42-CSRF', errorKey: 'intra42_error' },
} as const;

export type OAuthProvider = keyof typeof oauthProviders;
export const oauthProviderOrder: OAuthProvider[] = ['google', 'facebook', '42'];
