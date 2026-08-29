# auth-service Requirements

## Implemented

- [x] register with
    - [x] email address
    - [x] username
    - [x] last name
    - [x] first name
    - [x] protected password
- [x] login with
    - [x] username
    - [x] password
- [x] log out with one click from any pages on the site

## Not Implemented

- [ ] forgot password
    - [ ] receive an email allowing to reset password
- [ ] users can upload an avatar, with a default avatar if non provided
- [ ] modify email address, profile picture and information
- [ ] implement remote authentication with OAuth 2.0
    - [ ] Google
    - [ ] Facebook
    - [ ] 42 strategy
- [ ] implement a complete 2FA (Two-Factor Authentication for the users)
- [ ] users have a profile page displaying their information and can view the profile of any user, including their profile picture and information, but not their email address
- [ ] SPA frontend for everything we implemented in auth and profile service
