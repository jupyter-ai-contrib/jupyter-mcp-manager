import {
  JupyterFrontEnd,
  JupyterFrontEndPlugin
} from '@jupyterlab/application';
import { IThemeManager } from '@jupyterlab/apputils';
import { PageConfig } from '@jupyterlab/coreutils';
import { ISettingRegistry } from '@jupyterlab/settingregistry';
import { ITranslator, nullTranslator } from '@jupyterlab/translation';
import { IFormRendererRegistry } from '@jupyterlab/ui-components';

import { McpManager } from './mcp-manager';
import { McpServersSettings } from './mcp-servers-settings';
import { IMcpManager, PLUGIN_IDS } from './tokens';

/**
 * Main extension plugin.
 * This plugin provides:
 * - A settings panel for managing MCP servers (via ISettingRegistry)
 * - An IMcpManager service (via token) that is the source of truth for MCP server configs
 */
const plugin: JupyterFrontEndPlugin<IMcpManager> = {
  id: PLUGIN_IDS.manager,
  description: 'A JupyterLab extension to manage MCP servers.',
  autoStart: true,
  provides: IMcpManager,
  optional: [
    IFormRendererRegistry,
    ISettingRegistry,
    ITranslator,
    IThemeManager
  ],
  activate: async (
    app: JupyterFrontEnd,
    formRenderer: IFormRendererRegistry | null,
    settingRegistry: ISettingRegistry | null,
    translator: ITranslator | null,
    themeManager: IThemeManager | null
  ): Promise<IMcpManager> => {
    console.log('JupyterLab extension jupyter-mcp-manager is activated!');

    const trans = translator ?? nullTranslator;
    const serverSettings = app.serviceManager.serverSettings;

    const settings = await settingRegistry?.load(PLUGIN_IDS.manager);

    // The server extension advertises itself in the page config. Without it
    // (e.g. in JupyterLite), skip the backend requests to avoid 404 errors.
    const hasBackend =
      PageConfig.getOption('jupyterMcpManagerBackend').toLowerCase() === 'true';

    // The administrator can lock the user configuration, through the
    // `McpManagerExtension.allow_user_config` server option, or the
    // `mcpManagerLockUserConfig` page config option (e.g. in JupyterLite).
    const allowUserConfig =
      String(PageConfig.getOption('mcpManagerLockUserConfig')).toLowerCase() !==
      'true';

    const manager = new McpManager({
      serverSettings,
      settings,
      allowUserConfig,
      hasBackend
    });

    // Register settings panel
    if (settings) {
      formRenderer?.addRenderer(`${plugin.id}.mcpSettings`, {
        fieldRenderer: (props: any) =>
          McpServersSettings({
            manager,
            settings,
            translator: trans,
            themeManager: themeManager ?? undefined,
            ...props
          })
      });
    }

    return manager;
  }
};

export default plugin;
export { IMcpManager, McpManager };
