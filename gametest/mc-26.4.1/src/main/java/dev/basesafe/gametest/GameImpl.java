package dev.basesafe.gametest;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.renderer.block.BlockStateModelSet;
import net.minecraft.client.renderer.block.dispatch.BlockStateModel;
import net.minecraft.client.renderer.block.dispatch.BlockStateModelPart;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.util.RandomSource;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockState;

import net.fabricmc.fabric.api.client.gametest.v1.context.TestDedicatedServerConnection;
import net.fabricmc.fabric.api.client.gametest.v1.context.TestSingleplayerContext;

/** The few calls that are different in Minecraft 26.x. */
final class GameImpl {
	static final String VERSION = "26.4.1";

	static Block block(String name) {
		return BuiltInRegistries.BLOCK.getValue(Identifier.withDefaultNamespace(name));
	}

	static String name(Block block) {
		return BuiltInRegistries.BLOCK.getKey(block).toString();
	}

	static Screen screen(Minecraft mc) {
		return mc.gui.screen();
	}

	static boolean loading(Minecraft mc) {
		return mc.gui.overlay() != null;
	}

	static boolean missing(Minecraft mc, BlockState state) {
		BlockStateModelSet models = mc.getModelManager().getBlockStateModelSet();
		return models.get(state) == models.missingModel();
	}

	/** How many different models the game picks for this state over the given positions. */
	static int distinctModels(Minecraft mc, BlockState state, List<BlockPos> positions) {
		BlockStateModel model = mc.getModelManager().getBlockStateModelSet().get(state);
		Set<List<Integer>> seen = new HashSet<>();
		RandomSource random = RandomSource.create();
		for (BlockPos pos : positions) {
			List<BlockStateModelPart> parts = new ArrayList<>();
			random.setSeed(state.getSeed(pos)); // exactly what the block renderer does
			model.collectParts(random, parts);
			List<Integer> ids = new ArrayList<>();
			for (BlockStateModelPart part : parts) {
				ids.add(System.identityHashCode(part));
			}
			seen.add(ids);
		}
		return seen.size();
	}

	static void waitForChunks(TestSingleplayerContext world) {
		world.getConnection().waitForChunksRender();
	}

	static void waitForChunks(TestDedicatedServerConnection connection) {
		connection.waitForChunksRender();
	}

	private GameImpl() {
	}
}
