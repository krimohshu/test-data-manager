# Minimal-overhead Azure footprint for the Test Data Manager:
#   Container Apps (scale-to-zero, managed TLS) + PostgreSQL Flexible (Burstable B1ms) + ACR (Basic)
terraform {
  required_version = ">= 1.9"
  required_providers {
    azurerm = { source = "hashicorp/azurerm", version = "~> 5.16" }
  }
  # Store state in Azure Storage (uncomment and fill in):
  # backend "azurerm" {
  #   resource_group_name  = "rg-tfstate"
  #   storage_account_name = "sttfstate"
  #   container_name       = "tfstate"
  #   key                  = "tdm.tfstate"
  # }
}

provider "azurerm" {
  features {}
}

resource "azurerm_resource_group" "tdm" {
  name     = "rg-${var.name}"
  location = var.location
  tags     = var.tags
}

resource "azurerm_log_analytics_workspace" "tdm" {
  name                = "log-${var.name}"
  resource_group_name = azurerm_resource_group.tdm.name
  location            = azurerm_resource_group.tdm.location
  sku                 = "PerGB2018"
  retention_in_days   = 30
  tags                = var.tags
}

resource "azurerm_container_registry" "tdm" {
  name                = var.acr_name
  resource_group_name = azurerm_resource_group.tdm.name
  location            = azurerm_resource_group.tdm.location
  sku                 = "Basic"
  admin_enabled       = false
  tags                = var.tags
}

# Identity the container app uses to pull from ACR (no registry passwords)
resource "azurerm_user_assigned_identity" "tdm" {
  name                = "id-${var.name}"
  resource_group_name = azurerm_resource_group.tdm.name
  location            = azurerm_resource_group.tdm.location
  tags                = var.tags
}

resource "azurerm_role_assignment" "acr_pull" {
  scope                = azurerm_container_registry.tdm.id
  role_definition_name = "AcrPull"
  principal_id         = azurerm_user_assigned_identity.tdm.principal_id
}

resource "azurerm_postgresql_flexible_server" "tdm" {
  name                          = "psql-${var.name}"
  resource_group_name           = azurerm_resource_group.tdm.name
  location                      = azurerm_resource_group.tdm.location
  version                       = "16"
  sku_name                      = "B_Standard_B1ms"
  storage_mb                    = 32768
  backup_retention_days         = 7
  administrator_login           = "tdmadmin"
  administrator_password        = var.db_password
  public_network_access_enabled = true # simplest option; see docs for VNet/private endpoint
  tags                          = var.tags

  lifecycle {
    ignore_changes = [zone]
  }
}

# 0.0.0.0 rule = "allow Azure services" (lets the Container App connect)
resource "azurerm_postgresql_flexible_server_firewall_rule" "azure" {
  name             = "allow-azure-services"
  server_id        = azurerm_postgresql_flexible_server.tdm.id
  start_ip_address = "0.0.0.0"
  end_ip_address   = "0.0.0.0"
}

resource "azurerm_postgresql_flexible_server_database" "tdm" {
  name      = "tdm"
  server_id = azurerm_postgresql_flexible_server.tdm.id
}

resource "azurerm_container_app_environment" "tdm" {
  name                       = "cae-${var.name}"
  resource_group_name        = azurerm_resource_group.tdm.name
  location                   = azurerm_resource_group.tdm.location
  log_analytics_workspace_id = azurerm_log_analytics_workspace.tdm.id
  tags                       = var.tags
}

resource "azurerm_container_app" "tdm" {
  name                         = "ca-${var.name}"
  resource_group_name          = azurerm_resource_group.tdm.name
  container_app_environment_id = azurerm_container_app_environment.tdm.id
  revision_mode                = "Single"
  tags                         = var.tags

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.tdm.id]
  }

  registry {
    server   = azurerm_container_registry.tdm.login_server
    identity = azurerm_user_assigned_identity.tdm.id
  }

  secret {
    name  = "database-url"
    value = "postgresql+psycopg://tdmadmin:${urlencode(var.db_password)}@${azurerm_postgresql_flexible_server.tdm.fqdn}:5432/tdm?sslmode=require"
  }

  secret {
    name  = "api-keys"
    value = join(",", var.api_keys)
  }

  ingress {
    external_enabled = true
    target_port      = 8000
    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  template {
    min_replicas = var.min_replicas # 0 = scale to zero when idle (cold start of a few seconds)
    max_replicas = 2

    container {
      name   = "tdm"
      image  = var.bootstrap_image # the pipeline replaces this with the ACR image
      cpu    = 0.5
      memory = "1Gi"

      env {
        name        = "DATABASE_URL"
        secret_name = "database-url"
      }
      env {
        name        = "TDM_API_KEYS"
        secret_name = "api-keys"
      }
    }
  }

  lifecycle {
    ignore_changes = [template[0].container[0].image] # image is owned by the Azure DevOps pipeline
  }

  depends_on = [azurerm_role_assignment.acr_pull]
}
