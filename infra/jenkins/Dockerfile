FROM jenkins/jenkins:2.479.1-lts-jdk17
USER root
RUN apt-get update && apt-get install -y --no-install-recommends docker.io curl nodejs npm python3 \
    && curl -fsSLo /usr/local/bin/kubectl https://dl.k8s.io/release/v1.31.2/bin/linux/amd64/kubectl \
    && chmod +x /usr/local/bin/kubectl \
    && rm -rf /var/lib/apt/lists/*
RUN groupadd -f docker && usermod -aG docker jenkins
USER jenkins
RUN jenkins-plugin-cli --plugins workflow-aggregator git credentials-binding timestamper
