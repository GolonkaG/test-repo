#!/usr/bin/bash
VENV_NAME=""
PIP_CONFIG_PATH="$HOME/pip.conf"

JFROG_USER_NAME=""
JFROG_TOKEN=""
JFROG_SECRET=""
JFROG_CERTIFICATES="/etc/ssl/certs/ca-certificates.crt"
JFROG_HOST="png.jfrog.io/artifactory/api/pypi/pg-oss-pypi-virtual/simple/"
JFROG_TRUSTED="png.jfrog.io/artifactory/api/pypi/pg-oss-pypi-virtual"
GCLOUD_ARTIFACT_REGISTRY='us-east4-docker.pkg.dev'

function green() {
    printf "\033[32m$1\033[m\n"
}

function wrap() {
    # Execute a command and print it out on screen only if it fails
    printf "🦄 \033[36m$1\033[m\n"
    shift
    ERR=0
    "$@" || ERR=$?
    if [[ $ERR != 0 ]]; then
        echo "Command exited with exitcode $ERR: $*" >&2
    fi
    return $ERR
}

function require_sourced() {
  # Check if this script is being sourced
  if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
      echo 'ERROR: Please source this script instead of running it.' >&2
      return 1
  fi
}

function deactivate_all_venvs(){
    wrap "Initialize conda " conda init bash &> /dev/null
    source "$HOME/.bashrc"
    wrap "Deactivating Conda environments " conda deactivate &> /dev/null
    # Deactivate any other environment
    if type deactivate &> /dev/null; then
        wrap "Deactivating other virtual environments" deactivate
    fi
}

function prepare_python_venv() {
    echo "Creating Python virtual environment"
    read -p "Please enter the name of the virtualenv: " venv_name
    read -p "Please enter the Python version to use (e.g. 3.9, 3.10): " python_version

    if conda info --envs | grep -q "^${venv_name}\b"; then
        wrap "Removing an existing venv: " conda env remove -n "${venv_name}" --yes
    fi

    wrap "Creating a new venv: " conda create -n "${venv_name}" python=$python_version --yes || return

    export VENV_NAME="${venv_name}"
}

function get_or_set_env_var() {
    local var_name=$1
    local var_help=$2
    local issecret=$3
    local input_value=""
    # Check if the environment variable is set and is not an empty string
    if [[ -n "${!var_name}" ]]; then
        echo "$var_name is set"
        return
    fi

    while [[ -z "$input_value" ]]; do
        # Prompt the user to supply the environment variable value
        if [[ "$issecret" == "secret" ]]; then
            read -s -p "Please enter the value for $var_name (e.g. $var_help) you input will be hidden: " input_value
            echo
        else
            read -p "Please enter the value for $var_name (e.g. $var_help): " input_value
        fi
        if [[ -z "$input_value" ]]; then
            echo "Please provide a non-empty value"
        fi
    done
    # Export the environment variable to make it available throughout the script
    export "$var_name=$input_value"
}

function google_cloud_auth() {
    get_or_set_env_var "GCLOUD_PROJECT" "dbce-aif-relval-dev-7cbe"
    gcloud config set project $GCLOUD_PROJECT

    local gaccount=$(gcloud auth list --format=json | grep -B 1 ACTIVE | grep account)
    if [[ -z "${gaccount}" ]]; then
        gcloud auth login
        gcloud auth application-default login
    fi

    yes | gcloud auth configure-docker $GCLOUD_ARTIFACT_REGISTRY
}

function require_jfrog_secret() {
    get_or_set_env_var "JFROG_USER_NAME" "dedicated app JFrog username"
    if [[ -n "$JFROG_SECRET" ]]; then
        return
    fi
    if [[ "$JFROG_USER_NAME" == "itsmlops.im" ]]; then
        echo "Shared itsmlops.im JFrog token is no longer supported. Please migrate to a dedicated application JFrog account." >&2
        return 1
    fi
    get_or_set_env_var "JFROG_TOKEN" "secret_token" "secret"
    if [[ -n "$JFROG_TOKEN" ]]; then
        export JFROG_SECRET="$JFROG_USER_NAME:$JFROG_TOKEN"
    fi
    get_or_set_env_var "JFROG_SECRET" "functional_user:secret_token" "secret"
    echo
    if [[ -z "$JFROG_SECRET" ]]; then
        echo "ERROR: JFROG_SECRET environment variable is required in format <user_name>:<token>" >&2
        sleep 2
        return 1
    fi
}

function mk_jfrog_uri() {
    echo "https://$JFROG_SECRET@$JFROG_HOST"
}

function configure_user_condarc() {
    cat <<EOF > $HOME/.condarc
channel_alias: https://${JFROG_USER_NAME}:${JFROG_TOKEN}@png.jfrog.io/artifactory/api/conda/pgg-dbce-conda-remote-2
channels:
- https://${JFROG_USER_NAME}:${JFROG_TOKEN}@png.jfrog.io/artifactory/api/conda/pgg-dbce-conda-remote-2
default_channels:
- https://${JFROG_USER_NAME}:${JFROG_TOKEN}@png.jfrog.io/artifactory/api/conda/pgg-dbce-conda-remote-2
ssl_verify: $JFROG_CERTIFICATES
EOF
    echo "~/.condarc file generated"
}

function configure_user_pip() {
    require_jfrog_secret
    wrap "Ensure the pip config directory exists" mkdir -p "$(dirname "$PIP_CONFIG_PATH")"
    if [[ -f "$PIP_CONFIG_PATH" ]]; then
        wrap "deleting the existing user-lvl pip config file to re-create it from scratch" rm "$PIP_CONFIG_PATH"
    fi
    echo "[global]" > "$PIP_CONFIG_PATH"
    echo "index-url = $(mk_jfrog_uri)" >> "$PIP_CONFIG_PATH"
    echo "trusted-host = $JFROG_TRUSTED"  >> "$PIP_CONFIG_PATH"
    green "Updated pip configuration at $PIP_CONFIG_PATH"
    export PIP_CONFIG_FILE=$PIP_CONFIG_PATH
    green "set PIP_CONFIG_FILE=$PIP_CONFIG_PATH"
}

function install_project() {
    wrap "Activating ${VENV_NAME} venv " conda activate "${VENV_NAME}"
    wrap "Updating pip " python -m pip install -U pip

    if [ -f requirements.txt ]; then
        wrap "Installing project " python -m pip install -e .
    fi
 
    wrap "Deactivating venv " conda deactivate

    green "Your project has been installed"
    green "Activate its virtual environment with:"
    green "    conda activate ${VENV_NAME}"
}

require_sourced
require_jfrog_secret
configure_user_condarc

# prepare venv
deactivate_all_venvs
prepare_python_venv

google_cloud_auth
configure_user_pip

install_project

unset JFROG_TOKEN
unset JFROG_SECRET # pip.config files still hold the secret
