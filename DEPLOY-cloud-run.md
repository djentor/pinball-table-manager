# Deploy to Google Cloud Run

The app runs as one small Cloud Run service behind Google sign-in (IAP), so only your Google
account can open it. It reads and commits the YAML in this repo using a GitHub token kept in
Secret Manager. For one user this normally stays inside Cloud Run's free tier.

Replace `PROJECT_ID`, `YOU@gmail.com` and, if you like, the region. Run these in Cloud Shell
(console.cloud.google.com, the `>_` button), which already has `gcloud` and `git`.

## 1. GitHub token

Create a fine-grained token at https://github.com/settings/personal-access-tokens/new
- Repository access: Only select repositories, `djentor/pinball-table-manager`
- Permissions: Contents, Read and write
- Set an expiry you're comfortable with (you'll update the secret when it expires).

## 2. One-time project setup

```bash
gcloud config set project PROJECT_ID
REGION=us-east1
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com iap.googleapis.com

# Store the token (paste it, press Enter, then Ctrl+D)
gcloud secrets create tm-github-token --data-file=-

# Let Cloud Run read it
PROJECT_NUMBER=$(gcloud projects describe PROJECT_ID --format='value(projectNumber)')
gcloud secrets add-iam-policy-binding tm-github-token \
  --member=serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com \
  --role=roles/secretmanager.secretAccessor
```

## 3. Deploy

```bash
git clone https://github.com/djentor/pinball-table-manager.git
cd pinball-table-manager
gcloud run deploy table-manager --source manager --region $REGION \
  --no-allow-unauthenticated --iap \
  --max-instances 1 --memory 256Mi \
  --set-env-vars TM_BACKEND=github,TM_REPO=djentor/pinball-table-manager,TM_BRANCH=main \
  --set-secrets GITHUB_TOKEN=tm-github-token:latest
```
(Cloud Shell's git clone will ask you to sign in, since the repo is private. Use your GitHub
username and the same token as the password.)

## 4. Sign-in (IAP)

Personal Google accounts have no Google Cloud organization, so IAP needs one console step the
first time:
1. Console > Security > Identity-Aware Proxy. If asked, set up the OAuth consent screen
   (Google Auth Platform): app name "Table Manager", audience External, your email as support
   contact. Add yourself as a test user.
2. Find the `table-manager` Cloud Run service in the list and make sure IAP is on.

Then grant access and let IAP call the service:
```bash
gcloud run services add-iam-policy-binding table-manager --region $REGION \
  --member=serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-iap.iam.gserviceaccount.com \
  --role=roles/run.invoker

gcloud iap web add-iam-policy-binding --region $REGION \
  --resource-type=cloud-run --service=table-manager \
  --member=user:YOU@gmail.com --role=roles/iap.httpsResourceAccessor
```

Open the URL that `gcloud run services describe table-manager --region $REGION` prints.
You'll be asked to sign in with Google, then the app loads.

## Updating the app

Pull, then run the same `gcloud run deploy` command from step 3. Data edits don't need a
redeploy: they're commits the running app reads straight from GitHub.

Reference: https://docs.cloud.google.com/run/docs/securing/identity-aware-proxy-cloud-run
