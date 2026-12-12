// Sign-in for the MCP server: one Entra app registration per environment. Claude signs people in with this app, and the
// server checks the tokens. Apart from main.bicep because what-if doesn't support Microsoft Graph resources.
targetScope = 'subscription'

extension microsoftGraphV1

@allowed(['dev', 'prod'])
param env string

@description('Short name of the organisation, used in every resource name.')
param org string

@description('The MCP server URL exactly as added to Claude. Entra only issues a token when the URL Claude sends matches it.')
param mcpServerUrl string

var appName = 'app-${org}-mcp-server-${env}'

resource app 'Microsoft.Graph/applications@v1.0' = {
  uniqueName: appName
  displayName: appName
  signInAudience: 'AzureADMyOrg'
  identifierUris: [mcpServerUrl]
  api: {
    requestedAccessTokenVersion: 2
    oauth2PermissionScopes: [
      {
        id: guid(appName, 'access_as_user')
        value: 'access_as_user'
        type: 'User'
        isEnabled: true
        adminConsentDisplayName: 'Use the distributor data MCP server'
        adminConsentDescription: 'Lets Claude use the distributor data MCP server as the signed-in user.'
        userConsentDisplayName: 'Use the distributor data MCP server'
        userConsentDescription: 'Lets Claude use the distributor data MCP server as you.'
      }
    ]
  }
  // Public client: Claude signs in with PKCE, so there is no client secret to store or rotate.
  publicClient: {
    redirectUris: [
      'https://claude.ai/api/mcp/auth_callback'
      'https://claude.com/api/mcp/auth_callback'
    ]
  }
}

// Only users assigned to the app can sign in. Assignments are made in Entra (Enterprise apps → the app → Users and
// groups), not here, so changing who has access needs no deployment.
resource servicePrincipal 'Microsoft.Graph/servicePrincipals@v1.0' = {
  appId: app.appId
  appRoleAssignmentRequired: true
}

output clientId string = app.appId
