-- EXPERIMENTAL (paso 4): lee la cola de KRAI y aplica preset + exporta la colección indicada.
local LrTasks = import "LrTasks"
local LrFileUtils = import "LrFileUtils"
local LrPathUtils = import "LrPathUtils"
local LrApplication = import "LrApplication"
local LrExportSession = import "LrExportSession"

local queue = LrPathUtils.child(LrPathUtils.getStandardFilePath("appData"), "KRAIAgentNext\\lightroom\\queue")
local doneDir = LrPathUtils.child(LrPathUtils.parent(queue), "done")

local function process(path)
  local f = io.open(path, "r"); local txt = f:read("*a"); f:close()
  local preset = txt:match('"preset":%s*"([^"]*)"')
  local output = txt:match('"output":%s*"([^"]*)"')
  local id = txt:match('"id":%s*"([^"]*)"')
  local catalog = LrApplication.activeCatalog()
  local photos = catalog:getTargetPhotos()
  local dev = nil
  for _, folder in ipairs(LrApplication.developPresetFolders()) do
    for _, p in ipairs(folder:getDevelopPresets()) do
      if p:getName() == preset then dev = p end
    end
  end
  catalog:withWriteAccessDo("KRAI preset", function()
    if dev then for _, ph in ipairs(photos) do ph:applyDevelopPreset(dev) end end
  end)
  local session = LrExportSession({ photosToExport = photos, exportSettings = {
    LR_export_destinationType = "specificFolder", LR_export_destinationPathPrefix = output,
    LR_export_useSubfolder = false, LR_format = "JPEG", LR_jpeg_quality = 0.9 } })
  session:doExportOnCurrentTask()
  LrFileUtils.createAllDirectories(doneDir)
  local out = io.open(LrPathUtils.child(doneDir, id .. ".json"), "w")
  out:write('{"ok": true, "count": ' .. #photos .. '}'); out:close()
  LrFileUtils.delete(path)
end

LrTasks.startAsyncTask(function()
  while true do
    if LrFileUtils.exists(queue) then
      for file in LrFileUtils.files(queue) do
        LrTasks.pcall(process, file)
      end
    end
    LrTasks.sleep(3)
  end
end)
