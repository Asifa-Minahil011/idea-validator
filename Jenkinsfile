// Delivery pipeline. GitHub Actions protects main; Jenkins ships what is merged and runs the nightly evaluation.
// Credentials (Jenkins > Credentials): "kubeconfig" (Secret file). Never put it in the repo.
pipeline {
  agent any
  triggers {
    pollSCM('H/2 * * * *')      // a GitHub webhook cannot reach a laptop: poll instead (or use ngrok)
    cron('H 2 * * *')           // nightly full evaluation
  }
  environment {
    REGISTRY   = 'localhost:5001'
    KUBECONFIG = credentials('kubeconfig')
    NS         = 'idea-validator'
    SERVICES   = 'gateway ui agentops tools kb'   // add more as A and B add Dockerfiles: scouts tools kb scorer verdict critic orchestrator agentops
  }
  options { timeout(time: 30, unit: 'MINUTES'); disableConcurrentBuilds() }

  stages {
    stage('Checkout') {
      steps {
        checkout scm
        script { env.TAG = sh(returnStdout: true, script: 'git rev-parse --short=7 HEAD').trim() }
      }
    }
    stage('Test') {
      steps {
        sh 'cd services/gateway && npm ci && npm run lint && npm test'
        sh 'cd services/agentops && python3 -m venv .venv && .venv/bin/pip install -q -r requirements-dev.txt && .venv/bin/pytest -q'
      }
    }
    stage('Build and push') {
      steps { sh './scripts/push_images.sh $TAG $SERVICES' }
    }
    stage('Deploy') {
      steps {
        sh '''
          kubectl apply -f k8s/10-config.yaml -f k8s/20-data.yaml -f k8s/40-ingress.yaml -f k8s/50-networkpolicy.yaml
          # render the commit tag into each manifest, so Git (not a manual set-image) decides what runs
          for f in k8s/20-tools.yaml k8s/25-kb.yaml k8s/30-gateway.yaml k8s/31-ui.yaml k8s/32-agentops.yaml; do
            sed "/image: .*:dev/ s#:dev#:$TAG#" $f | kubectl apply -f -
          done
          kubectl -n $NS rollout status statefulset/qdrant --timeout=180s
          for s in $SERVICES; do
            kind=deploy; [ "$s" = agentops ] && kind=statefulset   # agentops owns a volume, so it is a StatefulSet
            kubectl -n $NS rollout status $kind/$s --timeout=180s
          done
        '''
      }
    }
    stage('Smoke test') {
      steps { sh './scripts/smoke_test.sh' }
    }
    stage('Nightly evaluation') {
      when { triggeredBy 'TimerTrigger' }
      steps {
        sh '''
          kubectl -n $NS delete job evaluation --ignore-not-found
          kubectl apply -f k8s/60-jobs.yaml
          ./scripts/check_eval.sh
        '''
      }
    }
  }
  post {
    failure {
      echo 'Pipeline failed: nothing promoted. If a deploy went bad: kubectl -n idea-validator rollout undo deploy/<name>'
    }
    success { echo "Deployed ${env.TAG}" }
  }
}
